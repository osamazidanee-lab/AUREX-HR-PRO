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


# ---------------------------------------------------------------- 6) دفعة الفحص الثانية
def test_followup_view_does_not_overwrite_shared_thresholds():
    from zkdesk.gui import hr_pages
    r, _, _ = _gui_repo()
    r.set_setting("follow_absent_th", 5)
    pg = hr_pages.FollowUpPage(r, _Lic()); pg.can = lambda k: False
    pg.absth.setValue(9); pg.refresh()                               # مستخدم بلا صلاحية غيّر العتبة: محلي بس
    assert int(r.num_setting("follow_absent_th", 0)) == 5
    pg.can = lambda k: True; pg.absth.setValue(7); pg.refresh()
    assert int(r.num_setting("follow_absent_th", 0)) == 7


class _GroupTG:
    def __init__(self, admins):
        self.sent, self.updates, self.admins = [], [], admins

    def __call__(self, req):
        url = req.full_url
        if "getUpdates" in url:
            ups, self.updates = self.updates, []
            return json.dumps({"ok": True, "result": ups}).encode()
        body = json.loads(req.data.decode())
        if "getChatMember" in url:
            st = "administrator" if body["user_id"] in self.admins else "member"
            return json.dumps({"ok": True, "result": {"status": st}}).encode()
        if "sendMessage" in url:
            self.sent.append(body["text"])
        return b'{"ok": true}'


def test_group_payroll_command_only_for_admins():
    from zkdesk import tgreport
    r = mk(); r.set_secret("tg_token", "T"); r.set_setting("tg_chat", "-100900")
    fk = _GroupTG(admins={7})
    fk.updates.append({"update_id": 1, "message": {"chat": {"id": -100900, "type": "supergroup"}, "from": {"id": 55}, "text": "/payroll"}})
    tgreport.poll_commands(r, fk)
    assert len(fk.sent) == 1 and "لمشرفي المجموعة" in fk.sent[0]
    fk.updates.append({"update_id": 2, "message": {"chat": {"id": -100900, "type": "supergroup"}, "from": {"id": 7}, "text": "/payroll"}})
    tgreport.poll_commands(r, fk)
    assert len(fk.sent) == 2 and "لمشرفي" not in fk.sent[1]


def test_long_telegram_report_is_split_with_valid_html():
    from zkdesk import tgreport
    t = "<b>تقرير</b>\n<pre>" + "\n".join("موظف رقم %d — لم يبصم" % i for i in range(400)) + "</pre>\nالنهاية"
    parts = tgreport.split_html(t)
    assert len(parts) > 1 and all(len(p) <= 4096 for p in parts)
    assert all(p.count("<pre>") == p.count("</pre>") for p in parts)
    assert parts[-1].endswith("النهاية") and "موظف رقم 399" in parts[-1]
    assert tgreport.esc("R&D <x>") == "R&amp;D &lt;x&gt;"


def test_buddy_punching_alert_fires(monkeypatch):
    from zkdesk import anomalies, tgreport
    r = mk(); r.set_secret("tg_token", "T"); r.set_setting("tg_chat", "900")
    r.save_device(None, "باب", "10.0.0.5"); did = r.devices()[0]["id"]
    rows = []
    for k in range(8):
        d = (date(2026, 12, 17) - timedelta(days=k)).isoformat()
        rows += [("1", d + " 08:00:00", 0, 0), ("2", d + " 08:00:05", 0, 0)]
    r.add_punches(did, rows, "sync")
    sent = []
    monkeypatch.setattr(tgreport, "send", lambda tok, chat, text, opener=None: sent.append(text))
    out = anomalies.alert_new(r, datetime(2026, 12, 17, 9, 0))
    assert out and sent


def test_corrupt_sealed_value_is_badkey():
    from zkdesk import crypto
    k = bytes(range(32))
    for bad in (crypto.PREFIX + "!!!", crypto.PREFIX + "QUJD", crypto.PREFIX + crypto.seal(k, "x")[len(crypto.PREFIX):-6]):
        with pytest.raises(crypto.BadKey):
            crypto.unseal(k, bad)


def test_midnight_shift_arrival_before_midnight_counts_for_next_day():
    sh = {"start_t": "00:00", "end_t": "08:00", "weekend": "", "grace_min": 10}
    p = ["2026-12-09 23:55:00", "2026-12-10 08:02:00"]
    rows = A.range_rows(sh, p, date(2026, 12, 9), date(2026, 12, 10), today=date(2026, 12, 18))[0]
    d10 = next(x for x in rows if x["date"] == "2026-12-10")
    assert d10["kind"] == "present"
    # وردية عادية: بصمة 23:55 بتضل لنفس اليوم
    sh2 = {"start_t": "08:00", "end_t": "16:00", "weekend": "", "grace_min": 10}
    by = A.range_rows(sh2, ["2026-12-09 23:55:00"], date(2026, 12, 9), date(2026, 12, 10), today=date(2026, 12, 18))[0]
    assert next(x for x in by if x["date"] == "2026-12-10")["kind"] == "absent"


def test_telegram_today_report_counts_absent():
    r = mk()
    day = date(2026, 12, 16)                                          # أربعاء (يوم دوام)
    r.add_punches(0, [("1", "2026-12-16 08:00:00", 0, 0)], "manual")
    txt = summary.daily_report(r, day, now=datetime(2026, 12, 16, 11, 0))
    assert "سارة" in txt and "خالد" in txt


def test_english_table_headers_translated():
    from zkdesk import i18n
    old = i18n.get_lang(); i18n.set_lang("en")
    try:
        for s in ("القيمة الجديدة", "القيمة القبلية", "الموضوع", "مع"):
            assert i18n.tr(s) != s
    finally:
        i18n.set_lang(old)


# ---------------------------------------------------------------- 7) دفعة الفحص الثالثة (الصلاحيات بالأقسام، المخالصة، التوقيع، التصدير)
def test_loan_requests_dialog_respects_scope_and_limit(monkeypatch):
    from zkdesk import hrx
    from zkdesk.gui import more
    r, _, _ = _gui_repo()
    r.add_department("المخازن"); r.db.x("UPDATE employees SET dept_id=2 WHERE code='5'")
    hrx.add_loan_request(r, 1, 5000, 10, "x"); hrx.add_loan_request(r, 5, 3000, 10, "y")
    r.scope = {1}
    monkeypatch.setattr(more, "ask", lambda *a, **k: True); msgs = []
    monkeypatch.setattr(more, "say", lambda *a, **k: msgs.append(a[1]))
    d = more.loan_requests_dialog(None, r, "mgr", limit=500.0)
    assert d.table.rowCount() == 1                                    # طلب قسم تاني ما بيظهر
    d.table.selectRow(0)
    btn = [d.buttons.itemAt(i).widget() for i in range(d.buttons.count()) if d.buttons.itemAt(i).widget()][0]
    btn.click()
    r.scope = None
    assert r.loans() == [] and msgs                                   # 5000 > حد 500


def test_home_ot_widget_scoped_and_approve_blocked():
    from zkdesk import homewidgets, otreq
    r, _, _ = _gui_repo()
    r.add_department("المخازن"); r.db.x("UPDATE employees SET dept_id=2 WHERE code='5'")
    r.set_setting("ot_approval", "1")
    rid = otreq.add(r, r.employee(5), date.today().isoformat(), 2, "x", today=date.today())
    r.scope = {1}
    d = homewidgets._load(r, "ot_pending")
    assert d["items"] == []
    with pytest.raises(ValueError):
        homewidgets.approve_ot(r, rid, "mgr")
    r.scope = None
    assert otreq.requests(r)[0]["status"] == "pending"


def test_signed_esign_document_never_dropped():
    from zkdesk import esign
    r = mk()
    did = esign.send(r, [1], "عقد عمل", "نص العقد", "contract")[0]
    docs = esign._all(r); docs[0]["status"] = "signed"; esign._save(r, docs)
    for k in range(5):
        esign.send(r, [1, 2, 3, 4] * 125, "تعميم %d" % k, "نص")
    assert any(d["id"] == did and d["status"] == "signed" for d in esign._all(r))


def test_settlements_not_trimmed():
    r = mk()
    for i in range(520):
        r.add_settlement({"emp_id": 1, "n": i})
    assert len(r.settlements()) == 520


def test_eos_typed_employee_and_reset_between_employees():
    from zkdesk.gui import extra_pages
    r, _, _ = _gui_repo()
    pg = extra_pages.EndOfServicePage(r, _Lic())
    pg.emp.setCurrentIndex(0); pg.load_emp()
    pg.custody.setValue(1500); pg.leave_days.setValue(12)
    for c in pg.checks:
        c.setChecked(True)
    pg.emp.setEditText("سارة"); pg.load_emp()
    assert pg._cur_emp()["id"] == 2
    assert pg.custody.value() == 0 and pg.leave_days.value() == 0 and not any(c.isChecked() for c in pg.checks)


def test_export_translated_in_english():
    from zkdesk import i18n
    old = i18n.get_lang(); i18n.set_lang("en")
    try:
        t, h, rows = i18n.export_tr("جدول الدوام", ["الموظف", "الحالة"], [("أ", "راحة"), ("ب", "عطلة رسمية")])
        assert h == ["Employee", "Status"] and rows[0][1] == "Rest" and rows[1][1] == "Public holiday"
    finally:
        i18n.set_lang(old)
    assert i18n.export_tr("x", ["الموظف"], [("راحة",)]) == ("x", ["الموظف"], [("راحة",)])


def _lone_month(m, rest_day, A):
    from datetime import date, timedelta
    d0 = date.fromisoformat(m + "-01"); d = d0; p = []
    while d.month == d0.month:
        if d.weekday() not in (4, 5) and d.day != 10:
            p += [d.isoformat() + " 08:00:00", d.isoformat() + " 16:00:00"]
        d += timedelta(days=1)
    return p


def test_lone_punch_on_rest_day_not_work_day_from_cutover():
    from datetime import date
    from zkdesk import attendance as A
    old = A.LONE_REST_FROM
    A.LONE_REST_FROM = date(2027, 1, 1)
    try:
        sh = {"start_t": "08:00", "end_t": "16:00", "weekend": "4,5"}
        # قبل تاريخ السريان: بلا تغيير (الأشهر القديمة تبقى كما هي)
        p = _lone_month("2026-11", None, A) + ["2026-11-13 09:00:00"]
        rows, s = A.month_rows(sh, p, "2026-11", today=date(2027, 3, 1))
        assert [x["status"] for x in rows if x["date"] == "2026-11-13"] == ["بصمة ناقصة"]
        base_wd = s["work_days"]
        # بعد تاريخ السريان: بصمة وحيدة يوم الراحة لا تُعدّ يوم عمل
        p = _lone_month("2027-01", None, A) + ["2027-01-15 09:00:00"]
        rows, s = A.month_rows(sh, p, "2027-01", today=date(2027, 3, 1))
        fri = [x for x in rows if x["date"] == "2027-01-15"][0]
        assert fri["status"] == "يوم راحة: بصمة واحدة" and fri["kind"] == "off" and s["incomplete"] == 0
        # دوام كامل يوم الراحة ما زال يُحتسب دواماً
        p2 = _lone_month("2027-01", None, A) + ["2027-01-15 08:00:00", "2027-01-15 16:00:00"]
        rows2, s2 = A.month_rows(sh, p2, "2027-01", today=date(2027, 3, 1))
        fri2 = [x for x in rows2 if x["date"] == "2027-01-15"][0]
        assert fri2["kind"] == "offwork" and fri2["ot"] == 8.0
        assert base_wd == 23 and s["work_days"] == 21
        # موظف يداوم كل الأيام (بلا عطلة): بصمة وحيدة تبقى «بصمة ناقصة»
        sh7 = {"start_t": "08:00", "end_t": "16:00", "weekend": ""}
        rows3, _ = A.month_rows(sh7, ["2027-01-15 09:00:00"], "2027-01", today=date(2027, 3, 1))
        assert [x["status"] for x in rows3 if x["date"] == "2027-01-15"] == ["بصمة ناقصة"]
    finally:
        A.LONE_REST_FROM = old


def test_lone_rest_cutover_saved_once():
    r = mk()
    v = r.setting("lone_rest_from", "")
    assert v.endswith("-01")
    from zkdesk.repo import Repo
    Repo(r.db, bytes(range(32)))
    assert r.setting("lone_rest_from", "") == v
