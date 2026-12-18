"""100.39.1 — فحص شامل: صلاحيات جوال المدير وتيليجرام، والحسابات والقاعدة."""
import json, os, sys
from datetime import date

sys.path.insert(0, os.path.dirname(__file__))
from test_mobile import mk, call
from zkdesk import mobile, otreq, hrx, tgreq


def _paired(repo, user):
    st = mobile.State(repo)
    code = st.new_code()
    out = json.loads(mobile.handle(st, "POST", "/api/v1/pair", json.dumps({"code": code, "vcode": st.vcode, "name": "p", "dev": "abc", "cert": mobile.CERT_APP_SHA256}).encode(), {}, "192.168.1.5")[2])
    with st.lock:
        st.pending[out["pair_id"]]["user"] = user
    assert st.decide(out["pair_id"], True)
    r = json.loads(mobile.handle(st, "POST", "/api/v1/pair/status", json.dumps(out).encode(), {}, "192.168.1.5")[2])
    return st, r["device_id"], r["secret"]


def st_of(st, did, sec, *a):
    try:
        return call(st, did, sec, *a)[0]
    except mobile.ApiError as ex:
        return ex.status


def _setup():
    repo = mk(); repo.set_setting("ot_approval", "1")
    eid = repo.add_employee(code="7", name_ar="سارة", hourly_rate=10, salary_type="hourly")
    uid = repo.add_user("leaveboss", "Leave Boss", "Str0ng!Passw0rd#x", "custom", "leaves,leaves.approve",
                        {"perms_x": "-act.overtime.approve,-act.loans.approve"})
    return repo, eid, uid


def test_phone_cannot_approve_what_account_cannot():
    repo, eid, uid = _setup()
    st, did, sec = _paired(repo, "leaveboss")
    rid = otreq.add(repo, repo.employee(eid), date.today(), 8)
    hrx.add_loan_request(repo, eid, 500, 2, "x"); lid = hrx.loan_requests(repo)[0]["id"]
    b = json.dumps({"action": "approve"}).encode()
    for kind, i in (("ots", rid), ("loans", lid)):
        assert st_of(st, did, sec, "POST", "/api/v1/inbox/%s/%d" % (kind, i), b) == 403
    assert otreq.get(repo, rid)["status"] == "pending" and hrx.loan_requests(repo, "approved") == []
    box = json.loads(call(st, did, sec, "GET", "/api/v1/inbox")[2])
    assert box["ots"] == [] and box["loans"] == []


def test_phone_stops_when_account_disabled_or_deleted():
    repo, eid, uid = _setup()
    st, did, sec = _paired(repo, "leaveboss")
    assert st_of(st, did, sec, "GET", "/api/v1/inbox") == 200
    repo.db.x("UPDATE users SET active=0 WHERE id=?", (uid,))
    assert st_of(st, did, sec, "GET", "/api/v1/inbox") == 403
    repo.db.x("UPDATE users SET active=1, perms='reports' WHERE id=?", (uid,))
    assert st_of(st, did, sec, "GET", "/api/v1/inbox") == 403        # ما عاد عنده اعتماد إجازات
    repo.db.x("DELETE FROM users WHERE id=?", (uid,))
    assert st_of(st, did, sec, "GET", "/api/v1/inbox") == 403


def test_telegram_group_member_cannot_approve():
    repo, eid, _ = _setup()
    rid = otreq.add(repo, repo.employee(eid), date.today(), 4)
    conf = {"token": "T", "chat": "-100555"}

    def op_status(status):
        return lambda q: (b'{"ok":true,"result":{"status":"%s"}}' % status.encode()) if "getChatMember" in q.full_url else b'{"ok":true}'
    cb = {"id": "1", "from": {"id": 999, "username": "member"}, "message": {"chat": {"id": -100555}}, "data": "ap:O:%d" % rid}
    assert tgreq.on_callback(repo, conf, cb, op_status("member")) == 0
    assert otreq.get(repo, rid)["status"] == "pending"
    assert tgreq.on_callback(repo, conf, cb, op_status("administrator")) == 1
    r = otreq.get(repo, rid)
    assert r["status"] == "approved" and "member" in r["decided_by"]


def test_telegram_private_chat_still_works():
    repo, eid, _ = _setup()
    rid = otreq.add(repo, repo.employee(eid), date.today(), 4)
    cb = {"id": "1", "from": {"id": 5}, "message": {"chat": {"id": 5}}, "data": "rj:O:%d" % rid}
    assert tgreq.on_callback(repo, {"token": "T", "chat": "5"}, cb, lambda q: b'{"ok":true}') == 1
    assert otreq.get(repo, rid)["status"] == "rejected"


# ------------------------------------------------------------------ القاعدة والحسابات
from zkdesk import attendance as A, backup, health, netsys, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db
import pytest

KEY = bytes(range(32))


def mkr():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    s = r.add_shift("x", "08:00", "16:00", weekend="4,5"); r.add_department("d")
    e = r.add_employee(code="1", name_ar="a", shift_id=s, dept_id=1, salary_type="monthly", base_salary=3000)
    return r, e


DEV = [("1", "2024-01-05 08:00:00", 1, 0), ("1", "2024-01-05 16:00:00", 1, 1), ("1", "2026-12-01 08:00:00", 1, 0)]


def test_archived_punches_not_resynced_and_archive_migrates():
    r, _ = mkr()
    assert r.add_punches(1, DEV) == 3
    assert health.archive_punches(r.db, "2025-01-01") == 2
    r.__dict__.pop("_cfg", None)
    assert r.add_punches(1, DEV) == 0                                   # الجهاز رجّع كل سجله
    assert health.archive_punches(r.db, "2025-01-01") == 0
    assert r.db.one("SELECT COUNT(*) n FROM punches_archive")["n"] == 2
    dst = Db.sqlite()
    c = netsys.migrate(r.db, dst)
    assert c.get("punches_archive") == 2 and netsys.verify_copy(r.db, dst) == []


def test_partial_restore_drops_orphans_and_skips_deleted_employees():
    r, e = mkr()
    blob = backup.make(r, "password123")
    e2 = r.add_employee(code="2", name_ar="b", shift_id=1, dept_id=1)
    r.add_leave(e2, "annual", "2026-12-01", "2026-12-02")
    r.db.insert("ot_requests", {"emp_id": e2, "day": "2026-12-10", "hours": 2, "status": "pending"})
    backup.restore(r, blob, "password123", tables=backup.SECTIONS["employees"])
    for t in ("leaves", "ot_requests"):
        assert r.db.one("SELECT COUNT(*) n FROM %s WHERE emp_id NOT IN (SELECT id FROM employees)" % t)["n"] == 0
    # نسخة فيها إجازة لموظف انحذف بعدها: استرجاع «الإجازات» بيتجاهلها بدل ما يفشل
    r2, a = mkr(); b = r2.add_employee(code="2", name_ar="b", shift_id=1, dept_id=1)
    r2.add_leave(a, "annual", "2026-12-01", "2026-12-01"); r2.add_leave(b, "annual", "2026-12-03", "2026-12-03")
    blob2 = backup.make(r2, "password123")
    r2.delete_employee(b)
    backup.restore(r2, blob2, "password123", tables=backup.SECTIONS["leaves"])
    assert [x["emp_id"] for x in r2.db.q("SELECT emp_id FROM leaves")] == [a]


def test_change_log_restore_is_admin_only():
    r, e = mkr()
    blob = backup.make(r, "password123")
    r.db.insert("change_log", {"ts": "2026-12-01", "usr": "x", "entity": "emp", "emp_id": e, "field": "base_salary"})
    n0 = r.db.one("SELECT COUNT(*) n FROM change_log")["n"]          # 100.41.0: + سطر «إضافة موظف»
    with pytest.raises(backup.BackupError):
        backup.restore(r, blob, "password123", tables=["change_log"], admin=False)
    assert r.db.one("SELECT COUNT(*) n FROM change_log")["n"] == n0


def test_second_decision_reports_already_decided():
    r, e = mkr(); otreq.set_enabled(r, True, today=date(2026, 11, 1))
    rid = otreq.add(r, r.employee(e), "2026-12-10", 2, today=date(2026, 12, 11))
    stale = otreq.get(r, rid)
    otreq.decide(r, rid, False, "a")
    orig = otreq.get
    otreq.get = lambda repo, i: dict(stale)                              # مدير تاني قرأ الطلب قبل القرار الأول
    try:
        assert otreq.decide(r, rid, True, "b") is None
    finally:
        otreq.get = orig
    assert otreq.get(r, rid)["status"] == "rejected"


def test_backdated_raise_and_loan_blocked_by_closed_month():
    r, e = mkr()
    r.payroll_set_state("2026-11", "closed", "admin")
    with pytest.raises(ValueError):
        r.salary_change(e, "2026-10-01", 4000, by="admin")
    with pytest.raises(ValueError):
        r.add_loan(e, 500, 250, "2026-10")
    r.add_loan(e, 500, 250, "2026-12")                                   # بعد الشهر المقفل: عادي


def test_annual_leave_split_across_years():
    r, e = mkr()
    lid = r.add_leave(e, "annual", "2026-12-27", "2027-01-07")
    r.set_leave_status(lid, "approved", "admin")
    _, u26, _ = r.annual_balance(e, 2026); _, u27, _ = r.annual_balance(e, 2027)
    stored = r.db.one("SELECT days FROM leaves WHERE id=?", (lid,))["days"]
    assert u26 > 0 and u27 > 0 and u26 + u27 == stored
    assert r.annual_used_map(2026)[e] == u26 and r.annual_used_map(2027)[e] == u27


def test_weekly_slip_respects_overtime_approval():
    from zkdesk import hrx
    r, e = mkr(); otreq.set_enabled(r, True, today=date(2026, 11, 1))
    r.add_punches(0, [("1", "2026-11-02 08:00:00", 0, 0), ("1", "2026-11-02 19:00:00", 0, 0)])
    w = hrx.week_pay(r, r.employee(e), hrx.week_start(date(2026, 11, 2)), today=date(2026, 12, 20))
    assert w["s"]["ot"] == 0 and w["pay"]["ot_pay"] == 0


# ------------------------------------------------------------------ اللغة
def test_new_pages_fully_english():
    """100.39.1: كل نص T() بصفحات 100.38/100.39 إله ترجمة كاملة (قبل كانت تطلع عربي أو نص بنص)."""
    import re
    from test_v100313_fit_lang import _t_literals
    from zkdesk import i18n
    ar = re.compile(r"[؀-ۿ]")
    here = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
    missing = []
    for rel in ("zkdesk/gui/otpages.py", "zkdesk/gui/setcenter.py", "zkdesk/gui/customizer.py", "zkdesk/gui/deptduty.py", "zkdesk/gui/backnav.py"):
        for s in _t_literals(os.path.join(here, rel)):
            if ar.search(s) and ar.search(i18n.T(s, "en")):
                missing.append((rel, s[:60]))
    assert not missing, missing[:15]


def test_overtime_header_says_requested():
    from zkdesk import i18n
    from zkdesk.gui import otpages
    assert [i18n.T(h, "en") for h in otpages.OvertimePage.H][3] == "Requested hours"


def test_night_shift_starting_before_noon():
    """مطعم 10:00 → 02:00 كل يوم: بصمة الدخول 10:00 كانت تنحسب خروج لليلة الأمس."""
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY)
    s = r.add_shift("N", "10:00", "02:00", weekend="")
    h = r.add_employee(code="2", name_ar="B", shift_id=s, salary_type="hourly", hourly_rate=10)
    for d in range(2, 5):
        r.add_punches(0, [("2", "2026-11-%02d 10:00:00" % d, 0, 0), ("2", "2026-11-%02d 02:00:00" % (d + 1), 0, 0)])
    x = A.month_all(r, "2026-11", h, today=date(2026, 12, 20))[0]
    days = {z["date"]: z for z in x["rows"]}
    assert all(days["2026-11-%02d" % d]["kind"] == "present" and days["2026-11-%02d" % d]["hours"] == 16 for d in range(2, 5))
    assert x["s"]["ot"] == 0 and x["s"]["hours"] == 48


def test_bulk_overtime_approval_one_batch():
    r, e = mkr(); otreq.set_enabled(r, True, today=date(2026, 11, 1))
    for d in (2, 3, 4):
        r.add_punches(0, [("1", "2026-11-%02d 08:00:00" % d, 0, 0), ("1", "2026-11-%02d 18:00:00" % d, 0, 0)])
    rid = otreq.add(r, r.employee(e), "2026-11-04", 1, today=date(2026, 11, 20))
    items = otreq.board(r, "2026-11", A.month_all(r, "2026-11", today=date(2026, 12, 20)))
    assert {x["status"] for x in items} == {"none", "pending"}
    n, errs = otreq.bulk(r, items, True, "admin")
    assert n == 3 and not errs
    assert A.month_all(r, "2026-11", e, today=date(2026, 12, 20))[0]["s"]["ot"] == 2 + 2 + 1
    assert otreq.get(r, rid)["status"] == "approved"
    r.payroll_set_state("2026-11", "closed", "admin")
    n, errs = otreq.bulk(r, [{"status": "none", "emp_id": e, "day": "2026-11-05", "worked": 1, "name": "a"}], True, "admin")
    assert n == 0 and errs


def _app_font():
    """نفس خط البرنامج الحقيقي (Cairo المضمّن). بدونه، جهاز ويندوز بلا شاشة بيقيس بخط بديل عرضه الضعف."""
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import fonts
    qa = QApplication.instance() or QApplication([])
    old = qa.font(); fonts.apply(qa)
    return lambda: qa.setFont(old)


def _with_lang(lang, fn):
    from zkdesk import i18n
    old = list(i18n._LANG)
    i18n._LANG[:] = [i18n._PATH, lang, 1e18]
    try:
        return fn()
    finally:
        i18n._LANG[:] = old


def test_menu_tile_text_never_clipped_and_translated():
    """100.39.1: الشرح تحت أيقونات القوائم كان ينقصّ (التحليلات التنبؤية، الانضباط الشهري، الفروع المستقلة)
    والاسم كان يطلع عربي بالواجهة الإنجليزية. كل بلاطة لازم تساع اسمها وشرحها كاملين."""
    import re
    from test_v100350 import _win, _close
    from zkdesk.gui import navroyal
    ar = re.compile(r"[؀-ۿ]")

    def run(lang):
        qa, r, w = _win()
        bad = []
        try:
            for gi in range(len(w.nav_items)):
                nav = navroyal.RoyalNav(w, gi); nav.show_group(gi); qa.processEvents()
                for t in nav.tiles:
                    th, sh = t.text_h()
                    if 10 + navroyal.ICON + 8 + th + 2 + sh + 3 > t.height():
                        bad.append(("clipped", lang, t.key, t.title_))
                    if lang == "en" and (ar.search(t.title_) or ar.search(t.sub)):
                        bad.append(("arabic", t.key, t.title_, t.sub))
                    if lang == "en":
                        assert t.ar_title                                     # الاسم العربي محفوظ للبحث
                nav.close()
        finally:
            _close(w)
        return bad
    bad = _with_lang("ar", lambda: run("ar")) + _with_lang("en", lambda: run("en"))
    assert not bad, bad[:10]


def test_menu_scrolls_instead_of_cutting_on_small_screen():
    """على شاشة قصيرة القائمة بتتمرّر (قبل كانت تنقصّ من تحت وتختفي الأيقونات والأزرار)."""
    from test_v100350 import _win, _close
    from zkdesk.gui import navroyal
    qa, r, w = _win()
    try:
        gi = max(range(len(w.nav_items)), key=lambda i: len(w.nav_items[i][1]))
        nav = navroyal.RoyalNav(w, gi); nav.show_group(gi); nav.layout().activate(); nav.adjustSize()
        from PySide6.QtCore import Qt
        nav.setWindowFlags(Qt.Tool | Qt.FramelessWindowHint)        # نافذة عادية بالاختبار: Qt.Popup بينسكر لحاله على offscreen حسب ترتيب الاختبارات
        full = nav.sizeHint().height()
        nav.show(); nav.resize(nav.width(), max(300, full - 200))
        for _ in range(4):
            qa.processEvents()
        sb = nav.scroll.verticalScrollBar()
        assert sb.maximum() > 0                                     # المحتوى كامل، بس بيتمرّر
        nav.close()
    finally:
        _close(w)


def test_settings_nav_titles_fit_in_english():
    """«Language and region» و«Notifications and sounds» كانوا ينقصّوا بقائمة الإعدادات."""
    from PySide6.QtGui import QFont, QFontMetrics
    from PySide6.QtWidgets import QWidget
    from test_v100350 import _win, _close
    from zkdesk.gui import setcenter

    def run():
        undo = _app_font(); qa, r, w = _win()
        try:
            b = setcenter.SettingsBody(w, r); b.resize(1300, 700); b.show(); qa.processEvents(); qa.processEvents()
            bad = []
            for row in b.rows:
                f = QFont(row.t.font()); px = float(row.t.styleSheet().split("font-size:")[1].split("px")[0])
                f.setPixelSize(int(round(px))); f.setBold(True)
                if QFontMetrics(f).horizontalAdvance(row.t.text()) > row.t.width() + 2:
                    bad.append((row.t.text(), row.t.width(), QFontMetrics(f).horizontalAdvance(row.t.text()), px, f.family(), row.width(),
                                [(type(x).__name__, x.width()) for x in row.findChildren(QWidget) if x.isVisible()][:6]))
            b.hide()
            return bad
        finally:
            _close(w); undo()
    assert not _with_lang("en", run)


def _widest(root, n=14):
    """تشخيص: أعرض العناصر الظاهرة (لمعرفة شو اللي بيفرض العرض لو فشل الاختبار على جهاز ثاني)."""
    from PySide6.QtWidgets import QWidget, QApplication
    xs = [x for x in root.findChildren(QWidget) if x.isVisible() and x.minimumSizeHint().width() > 250]
    xs.sort(key=lambda x: -x.minimumSizeHint().width())
    return [QApplication.font().family(), QApplication.font().pointSizeF()] + [
        (type(x).__name__, x.objectName(), x.minimumSizeHint().width(), (x.text()[:30] if hasattr(x, "text") and callable(x.text) else "")) for x in xs[:n]]


def test_employees_header_fits_1366():
    """لافتة الموظفين على 1366: ما في مسطرة أفقية، أسماء العدّادات كاملة، والأزرار بتصير أيقونات بدل ما تنقصّ."""
    from PySide6.QtWidgets import QPushButton
    from test_v100350 import _win, _close

    def run():
        undo = _app_font(); qa, r, w = _win()
        try:
            w.resize(1366, 768); w.show(); w.open("employees")
            for _ in range(6):
                qa.processEvents()
            pg = w.page("employees")
            for c in pg.stat:
                assert c.width() >= c.minimumWidth()
            hb = [b for b in pg.findChildren(QPushButton) if b.parentWidget() is not None and type(b.parentWidget()).__name__ == "_HeroBtns" and b.isVisible()]
            assert hb and all(b.width() + 2 >= b.sizeHint().width() for b in hb), [(b.text(), b.width(), b.sizeHint().width()) for b in hb]
            assert pg.minimumSizeHint().width() <= 1366 - 80, (pg.minimumSizeHint().width(), _widest(pg))   # بيساع شاشة 1366 بلا مسطرة أفقية
        finally:
            _close(w); undo()
    _with_lang("ar", run); _with_lang("en", run)


def test_schedule_page_with_custom_day_hours_opens():
    """موظف بدوام خاص لكل يوم بلا وردية مسمّاة كان يوقّع صفحة «جدول الدوام» (KeyError 'name')."""
    from test_v100350 import _win, _close
    qa, r, w = _win()
    try:
        e = r.employees()[0]
        r.update_employee(e["id"], shift_id=None, pattern_id=None, day_hours=";".join("%d=09:00-17:00" % d for d in range(7)))
        r.db.x("UPDATE shifts SET active=0")
        w.open("schedule"); qa.processEvents()
    finally:
        _close(w)


def test_user_avatar_letter_not_translated():
    """أول حرف من اسم المستخدم «م» كان يطلع «#» بالإنجليزي."""
    from zkdesk.gui import design2
    from zkdesk import i18n
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    flt = _with_lang("en", lambda: i18n.install_auto(app))
    try:
        c = _with_lang("en", lambda: (lambda c: (c.show(), QApplication.processEvents(), c)[2])(design2.UserCard("مدير", "x")))
        assert c.text() == "م"
        c.hide()
    finally:
        if flt is not None:                  # نوقف المرور الدوري كمان، وإلا بضل يترجم نوافذ الاختبارات اللي بعده
            flt.timer.stop(); app.removeEventFilter(flt); app._auto_tr = None
