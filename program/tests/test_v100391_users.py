"""100.39.1 — حسابات المستخدمين:
1) من يدير المستخدمين وهو مش مدير نظام ما بيعطي حساب (ولا حسابه هو) أوسع من قيوده: المنع التفصيلي، الأقسام، حد المبالغ، ساعات الدخول.
2) البرنامج المفتوح بيتابع حسابه: موقوف/محذوف/كلمة سر تغيّرت = قفل، صلاحيات جديدة = تسري فوراً، والقاعدة المعطّلة ما بتكسر شي.
3) مديرين نزّلوا بعض بنفس اللحظة من جهازين: بيضل مدير نظام نشط واحد على الأقل.
4) نافذة مستخدم قديمة ما بتمسح تعديل جهاز تاني (بتكتب اللي تغيّر بس، وبترفض لو نفس الحقل تغيّر).
5) أخطاء دخول لوحة الجوال ما بتقفل دخول البرنامج على الكمبيوتر.
6) المنع التفصيلي (تعديل/حذف) بيسري على النقر المزدوج وعلى الدوال نفسها مش الأزرار بس.
7) حذف مستخدم بيمسح «يغيّر كلمة السر أول ما يدخل» وربط جوالاته، والجوال المرتبط بيرفض لما القاعدة مش متاحة؛ وتعديل الحساب بينسجّل بملخّص."""
import json, os, sys, tempfile, threading, time
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import perms, schema
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))
PW = "Str0ng-Passw0rd!x"


def mk(path=":memory:", create=True):
    db = Db.sqlite(path)
    if create:
        schema.create(db)
    return Repo(db, KEY)


def _row(r, name):
    x = r.db.one("SELECT * FROM users WHERE username=?", (name,))
    return dict(x) if x else None


def _limited(r, name="mgr", keys=("employees", "employees.edit", "users", "reports"), deny="-act.*.delete", scope="3", mx=100, hours="08:00-16:59"):
    base = set(keys)                                          # + ظهور أقسامها (لو الواجهة سجّلت الأقسام)
    pstr, xstr = perms.encode(base | {k for k in perms.ALL if k.startswith("sec.") and perms.can(base, k)})
    r.add_user(name, "مدير محدود", "Bx7-Passw0rd1", "custom", pstr,
               {"perms_x": ",".join(x for x in (xstr, deny) if x), "dept_scope": scope, "max_amount": mx, "login_hours": hours})
    return _row(r, name)


# ---------------------------------------------------------------- 1) حدود من يدير المستخدمين
def test_manage_error_refuses_wider_limits():
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")
    me = _limited(r)
    base = {"employees", "employees.edit", "users", "reports"}
    np_, nx = perms.encode(base | {k for k in perms.ALL if k.startswith("sec.") and perms.can(base, k)})
    g_open = perms.parse({"role": "custom", "perms": np_, "perms_x": nx})
    g_deny = perms.parse({"role": "custom", "perms": np_, "perms_x": nx + ",-act.*.delete"})
    ok = {"dept_scope": "3", "max_amount": 50, "login_hours": "09:00-15:59"}
    assert perms.manage_error(me, None, g_deny, ok) == ""                                   # أضيق منه: مسموح
    assert "حذف" in perms.manage_error(me, None, g_open, ok)                                # بلا منع الحذف
    assert perms.manage_error(me, None, g_deny, dict(ok, dept_scope=""))                    # كل الأقسام
    assert perms.manage_error(me, None, g_deny, dict(ok, dept_scope="3,4"))                 # قسم مش إله
    assert perms.manage_error(me, None, g_deny, dict(ok, max_amount=0))                     # بلا حد
    assert perms.manage_error(me, None, g_deny, dict(ok, max_amount=500))                   # حد أعلى
    assert perms.manage_error(me, None, g_deny, dict(ok, login_hours=""))                   # بلا ساعات
    assert perms.manage_error(me, None, g_deny, dict(ok, login_hours="07:00-15:59"))        # ساعات أوسع
    assert perms.manage_error(me, None, g_deny, dict(ok, login_hours="22:00-02:59"))        # عبر منتصف الليل برّا ساعاته
    # منع لقسم بعينه + الحساب الجديد شايف القسم ومش ممنوع = رفض؛ مش شايفه = مسموح
    saved = (dict(perms.SECTION_BASE), dict(perms.IMPLIED), perms.GROUPS, perms.ALL, perms.LABEL, perms.EXT)
    if not perms.SECTION_BASE:
        perms.register_sections({"employees": ("الموظفون", "employees"), "reports": ("التقارير", "reports")})
    try:
        me2 = dict(me, perms_x=me["perms_x"] + ",-act.reports.export")
        assert perms.manage_error(me2, None, g_deny, ok)
        assert perms.manage_error(me2, None, g_deny | {"-act.reports.export"}, ok) == ""
        assert perms.manage_error(me2, None, g_deny | {"-sec.reports", "-reports"}, ok) == ""
        # «-act.*.delete» عند الفاعل يكفي بالحساب الجديد منعها بكل قسم ظاهر
        g0 = g_deny - {"-act.*.delete"}
        vis = [x for x in perms.SECTION_BASE if perms.can_section(g0, x)]
        assert "employees" in vis and "reports" in vis
        assert perms.manage_error(me, None, g0 | {"-act.%s.delete" % x for x in vis}, ok) == ""
        assert perms.manage_error(me, None, g0 | {"-act.%s.delete" % x for x in vis[1:]}, ok)       # قسم واحد ناقص
    finally:
        perms.SECTION_BASE.clear(); perms.SECTION_BASE.update(saved[0]); perms.IMPLIED.clear(); perms.IMPLIED.update(saved[1])
        perms.GROUPS, perms.ALL, perms.LABEL, perms.EXT = saved[2:]
    admin = _row(r, "admin")
    assert perms.manage_error(admin, None, g_open, {"dept_scope": "", "max_amount": 0, "login_hours": ""}) == ""   # مدير النظام: كل شيء


def test_user_dialog_refuses_wider_new_account(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import hr_pages
    r = mk(); r.add_user("admin", "a", PW, "admin", "*"); me = _limited(r)
    msgs = []
    monkeypatch.setattr(hr_pages, "say", lambda *a, **k: msgs.append(a[1] if len(a) > 1 else ""))
    d = hr_pages.UserDialog(r, None, actor=me)
    d.u.setText("mgr2"); d.fn.setText("x"); d.pw.setText("Qz9-Passw0rd-x"); d.pw2.setText("Qz9-Passw0rd-x")
    d.role.setCurrentIndex(d.role.findData("custom"))
    for k in ("employees", "employees.edit", "users", "reports"):
        d.cb[k].setChecked(True)
    d.dept_all.setChecked(True); d.max_amt.setValue(0); d.hrs_on.setChecked(False)
    d.save()
    assert _row(r, "mgr2") is None and msgs


def test_self_edit_keeps_own_permissions(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import hr_pages
    r = mk(); r.add_user("admin", "a", PW, "admin", "*"); me = _limited(r)
    monkeypatch.setattr(hr_pages, "say", lambda *a, **k: None)
    d = hr_pages.UserDialog(r, me, actor=me)
    assert d.self_locked and not d.dept_all.isEnabled() and not d.active.isEnabled()
    d.dept_all.setChecked(True); d.max_amt.setValue(0); d.hrs_on.setChecked(False); d.active.setChecked(False)
    for ac in d.acb.values():
        ac.setChecked(True)
    d.fn.setText("اسم جديد"); d.pw.setText("New-Passw0rd-77"); d.pw2.setText("New-Passw0rd-77")
    d.save()
    after = _row(r, "mgr")
    assert after["full_name"] == "اسم جديد"
    for k in ("role", "perms", "perms_x", "dept_scope", "max_amount", "login_hours", "active"):
        assert after[k] == me[k], k
    from zkapp import security
    assert security.check_user_pw(after, "New-Passw0rd-77")
    # مدير النظام بيعدّل حسابه عادي
    admin = _row(r, "admin")
    assert not hr_pages.UserDialog(r, admin, actor=admin).self_locked


def test_add_unit_user_never_wider_than_actor():
    from zkdesk import workunits
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")
    me = _limited(r, keys=("employees", "employees.salary", "users", "reports", "payroll", "loans", "adjust", "export"))
    with pytest.raises(ValueError):                                   # قسم 4 مش إله
        workunits.add_unit_user(r, {"name": "فرع", "depts": [3, 4]}, "br1", "b", "Br@nch2026!x", "accountant", actor=me)
    with pytest.raises(ValueError):                                   # صلاحيات ما بيملكها
        workunits.add_unit_user(r, {"name": "فرع", "depts": [3]}, "br9", "b", "Br@nch2026!x", "manager", actor=me)
    workunits.add_unit_user(r, {"name": "فرع", "depts": [3]}, "br2", "b", "Br@nch2026!y", "accountant", actor=me)
    u = _row(r, "br2")                                                # بيورث قيوده
    assert perms.scope(u) == {3} and float(u["max_amount"]) == 100 and u["login_hours"] == me["login_hours"]
    assert "-act.*.delete" in u["perms_x"]
    workunits.add_unit_user(r, {"name": "فرع", "depts": [3, 4]}, "br3", "b", "Br@nch2026!z", "manager", actor=_row(r, "admin"))
    assert perms.scope(_row(r, "br3")) == {3, 4} and float(_row(r, "br3")["max_amount"]) == 0


# ---------------------------------------------------------------- 2) الجلسة المفتوحة بتتابع حسابها
def _session(r, name):
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import pages, theme
    from zkdesk.gui import app as gui
    from test_v100350 import FakeLic
    pages.SYNC = True
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    r.set_setting("notif_tmr", "0")
    return qa, gui.MainWindow(r, FakeLic(), _row(r, name))


def _done(w):
    from test_v100350 import _close
    try:
        w._acct_timer.stop()
    except Exception:
        pass
    _close(w)


def test_session_follows_account_changes():
    from zkdesk.gui import pages
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")
    pstr, xstr = perms.encode({"employees", "employees.edit", "users", "reports"})
    uid = r.add_user("boss2", "m", "Bx7-Passw0rd1", "custom", pstr, {"perms_x": xstr})
    qa, w = _session(r, "boss2")
    try:
        assert w._acct_timer.isActive() and w._acct_timer.interval() == w.ACCT_EVERY_MS
        assert w.can("employees.edit") and w.can("users")
        # صلاحيات انسحبت من جهاز تاني ← بتسري بلا تسجيل خروج
        p2, x2 = perms.encode({"employees", "reports"})
        r.db.x("UPDATE users SET perms=?, perms_x=?, dept_scope='3' WHERE id=?", (p2, x2, uid))
        w.acct_recheck()
        assert not w.can("employees.edit") and not w.can("users") and r.scope == {3} and not w._locked
        # قاعدة مش متاحة: ولا خطأ ولا قفل
        orig = w._acct_read
        w._acct_read = lambda: (_ for _ in ()).throw(ConnectionError("down"))
        w.acct_recheck(); assert not w._locked
        w._acct_read = orig
        # gate: مرة كل 5 ثواني على الأكثر
        n = [0]
        w._acct_read = lambda: (n.__setitem__(0, n[0] + 1), orig())[1]
        w._acct_at = time.time(); w.acct_recheck(gate=True); assert n[0] == 0
        w._acct_at = 0; w.acct_recheck(gate=True); assert n[0] == 1
        w._acct_read = orig
        # الحساب انوقف ← قفل برسالة واضحة
        del pages.LAST_MSG[:]
        r.db.x("UPDATE users SET active=0 WHERE id=?", (uid,))
        w.acct_recheck()
        assert w._locked and any("أوقف مدير النظام حسابك" in m[1] for m in pages.LAST_MSG)
    finally:
        _done(w)


def test_session_locks_on_delete_and_password_change_and_unlocks():
    from zkdesk.gui import pages
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")
    uid = r.add_user("hr1", "m", "Bx7-Passw0rd1", "hr", perms.role_perms("hr"))
    qa, w = _session(r, "hr1")
    try:
        r.set_password(uid, "Other-Passw0rd-9")
        w.acct_recheck(); assert w._locked
        # فتح القفل بكلمة السر الجديدة ← بيكمل، والصلاحيات الجديدة بتسري
        w._locked = False; pages.SYNC = False
        r.db.x("UPDATE users SET perms='employees' WHERE id=?", (uid,))
        w._lock_dialog = lambda: True
        old_say = pages.say; pages.say = lambda *a, **k: None
        try:
            w.acct_recheck()
        finally:
            pages.say = old_say; pages.SYNC = True
        assert not w._locked and not w.can("leaves") and w.can("employees")
        w.acct_recheck(); assert not w._locked                    # كلمة السر صارت هي المرجع
        r.db.x("DELETE FROM users WHERE id=?", (uid,))
        w.acct_recheck(); assert w._locked
    finally:
        _done(w)


def test_session_without_db_row_is_not_watched():
    from zkdesk.gui import app as gui
    from test_v100350 import _win
    qa, r, w = _win()
    try:
        assert w._acct_base is not None                          # المدير موجود بالقاعدة
        w2 = gui.MainWindow(r, type(w.lc)(), {"id": 999, "username": "ghost", "role": "admin", "perms": "*"})
        assert w2._acct_base is None
        w2.acct_recheck(); assert not w2._locked
        _done(w2)
    finally:
        _done(w)


# ---------------------------------------------------------------- 3) آخر مدير نظام
def test_two_admins_demoting_each_other_keep_one_admin():
    path = os.path.join(tempfile.mkdtemp(), "race.db")
    A = mk(path); B = mk(path, create=False)
    a1 = A.add_user("alice", "Alice", PW, "admin", "*")
    b1 = A.add_user("bob", "Bob", PW + "y", "admin", "*")
    bar = threading.Barrier(2)
    for R in (A, B):                       # توقّف بعد الفحص القديم وقبل الكتابة (متل تأخير الشبكة)
        og = R._guard_admin
        R._guard_admin = lambda excl, _og=og: (_og(excl), bar.wait(5))
    errs = []

    def demote(R, who):
        try:
            R.update_user(who, "x", "viewer", perms.role_perms("viewer"), True, {})
        except ValueError as e:
            errs.append(e)
    ts = [threading.Thread(target=demote, args=(A, b1)), threading.Thread(target=demote, args=(B, a1))]
    [t.start() for t in ts]; [t.join(10) for t in ts]
    assert len(A.db.q("SELECT id FROM users WHERE active=1 AND (role='admin' OR perms='*')")) >= 1 and len(errs) == 1


def test_last_admin_rechecked_inside_transaction():
    r = mk(); a = r.add_user("alice", "A", PW, "admin", "*"); b = r.add_user("bob", "B", PW + "y", "admin", "*")
    r._guard_admin = lambda excl: None                    # حتى لو الفحص القديم ما شاف شي
    r.update_user(b, "B", "viewer", "employees", True, {})
    with pytest.raises(ValueError):
        r.update_user(a, "A", "viewer", "employees", True, {})
    assert _row(r, "alice")["role"] == "admin" and _row(r, "alice")["perms"] == "*"
    with pytest.raises(ValueError):
        r.delete_user(a)
    assert _row(r, "alice")


# ---------------------------------------------------------------- 4) تعديل من جهازين
def test_stale_dialog_does_not_undo_other_pc():
    path = os.path.join(tempfile.mkdtemp(), "shared.db")
    A = mk(path); B = mk(path, create=False)
    A.add_user("admin", "a", PW, "admin", "*")
    uid = A.add_user("acct", "Accountant", "Acc-0Passw0rd", "accountant", perms.role_perms("accountant"))
    rowA, rowB = _row(A, "acct"), _row(B, "acct")
    A.update_user(uid, rowA["full_name"], "viewer", perms.role_perms("viewer"), False,
                  {"perms_x": "", "dept_scope": "", "max_amount": 0, "login_hours": ""}, orig=rowA)
    # B (نافذة قديمة) غيّر الاسم بس ← الاسم بينكتب والإلغاء والتعطيل يضلّوا
    assert B.update_user(uid, "Accountant (renamed)", rowB["role"], rowB["perms"], bool(rowB["active"]),
                         {k: rowB[k] for k in ("perms_x", "dept_scope", "max_amount", "login_hours")}, orig=rowB) == ["full_name"]
    fin = _row(A, "acct")
    assert (fin["full_name"], fin["role"], fin["active"]) == ("Accountant (renamed)", "viewer", 0)
    # B غيّر نفس الحقل اللي غيّره A ← رفض بلا كتابة
    with pytest.raises(ValueError) as e:
        B.update_user(uid, "Accountant (renamed)", "hr", perms.role_perms("hr"), True, {}, orig=rowB)
    assert "جهاز آخر" in str(e.value) and _row(A, "acct")["role"] == "viewer"


def test_user_dialog_passes_snapshot(monkeypatch):
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    from zkdesk.gui import hr_pages
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")
    uid = r.add_user("acct", "Accountant", "Acc-0Passw0rd", "accountant", perms.role_perms("accountant"))
    admin = _row(r, "admin"); msgs = []
    monkeypatch.setattr(hr_pages, "say", lambda *a, **k: msgs.append(a[1] if len(a) > 1 else ""))
    d = hr_pages.UserDialog(r, _row(r, "acct"), actor=admin)
    r.db.x("UPDATE users SET active=0 WHERE id=?", (uid,))             # جهاز تاني عطّل الحساب
    d.fn.setText("Accountant 2"); d.save()
    fin = _row(r, "acct")
    assert fin["full_name"] == "Accountant 2" and fin["active"] == 0


# ---------------------------------------------------------------- 5) لوحة الجوال ما بتقفل البرنامج
def test_dash_failures_never_lock_desktop_login():
    from zkapp import security
    from zkdesk import mobile
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")

    class St:
        def __init__(s):
            s.repo, s.lock, s.dash = r, threading.Lock(), {}

        def now(s):
            return time.time()

        def fail(s, *a):
            pass
    st = St()
    security.ok_login("dash:admin")
    for i in range(7):
        with pytest.raises(mobile.ApiError):
            mobile.dash_route(st, "POST", "/dash/login", json.dumps({"u": "admin", "p": "wrong%d" % i}).encode(), {}, "203.0.113.%d" % i, lambda o: o)
    row = _row(r, "admin")
    assert perms.lock_minutes(row["locked_until"]) == 0 and int(row["fail_count"] or 0) == 0
    from zkdesk.gui import app as gui
    from PySide6.QtWidgets import QApplication
    QApplication.instance() or QApplication([])
    old = gui.msg; gui.msg = lambda *a, **k: None
    try:
        d = gui.LoginDialog(r.db, False); d.u.setText("admin"); d.p.setText(PW); d.accept = lambda: None
        d.go()
        assert d.user and d.user["username"] == "admin"            # دخول البرنامج شغّال
    finally:
        gui.msg = old
    security.ok_login("dash:admin")


# ---------------------------------------------------------------- 6) المنع التفصيلي على النقر المزدوج
def test_double_click_respects_action_blocks(monkeypatch):
    from zkdesk.gui import hr_pages, hrplus, pages
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")
    pstr, xstr = perms.encode({"users", "employees", "employees.edit", "sec.contracts"})
    r.add_user("lim", "Limited", "Kq4-Passw0rd9", "custom", pstr,
               {"perms_x": xstr + ",-act.users.edit,-act.users.delete,-act.users.add,-act.contracts.edit,-act.contracts.delete,-act.contracts.add"})
    r.add_user("clerk", "Clerk", "Clk-9Passw0rdz", "custom", pstr, {"perms_x": xstr})
    qa, w = _session(r, "lim")
    opened = []
    monkeypatch.setattr(hr_pages.UserDialog, "exec", lambda self: opened.append("user") or 0)
    monkeypatch.setattr(hrplus.ContractDialog, "exec", lambda self: opened.append("contract") or 0)
    try:
        w.open("users"); pg = w.page("users") if hasattr(w, "page") else w.pages["users"]
        row = [i for i, u in enumerate(pg.rows) if u["username"] == "clerk"][0]
        pg.t.setCurrentCell(row, 0); pg.t.doubleClicked.emit(pg.t.model().index(row, 0))
        pg.add(); pg.rm()
        assert opened == [] and _row(r, "clerk")
        cp = w.pages["contracts"]
        cp.rows = [{"id": 1, "no": "C1", "name": "x", "ecode": "1", "kind": "", "start_d": "", "end_d": "", "status": "active", "body": ""}]
        pages.fill(cp.t, [("C1", "x", "", "", "", "")]); cp.t.setCurrentCell(0, 0)
        deleted = []
        monkeypatch.setattr(r, "delete_contract", lambda cid: deleted.append(cid))
        cp.t.doubleClicked.emit(cp.t.model().index(0, 0)); cp.add(); cp.rm()
        assert opened == [] and deleted == []
    finally:
        _done(w)


# ---------------------------------------------------------------- 7) حذف مستخدم + سجل التعديل
def test_delete_user_forgets_pwforce_and_phone_links():
    from zkdesk import mobile
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")
    uid = r.add_user("sam", "Sam", "Kx9-Passw0rd-1", "hr", perms.role_perms("hr"))
    r.set_setting("pwforce_sam", "1"); r.set_secret("mdev_d1", "s3cret")
    r.set_setting("mobile_devices", json.dumps({"d1": {"name": "phone", "active": True, "account": "sam", "user": "sam", "perms": ["requests"]},
                                                "d2": {"name": "other", "active": True, "account": "admin", "user": "admin"}}))
    r.delete_user(uid)
    assert r.setting("pwforce_sam", "") == "" and not r.db.one("SELECT v FROM meta WHERE k='cfg_pwforce_sam'")
    devs = json.loads(r.setting("mobile_devices", "{}"))
    assert devs["d1"]["active"] is False and devs["d1"]["account"] == "" and r.secret("mdev_d1") == ""
    assert devs["d2"]["active"] is True
    # حساب جديد بنفس الاسم ما بيورث شي
    r.add_user("sam", "Sam 2", "Kx9-Passw0rd-2", "viewer", perms.role_perms("viewer"))
    assert mobile.dev_account(r, devs["d1"]) is None


def test_dev_account_fails_closed_on_db_error():
    from zkdesk import mobile
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")

    def boom(*a, **k):
        raise ConnectionError("down")
    r.db.one = boom
    with pytest.raises(mobile.ApiError) as e:
        mobile.dev_account(r, {"account": "admin"})
    assert e.value.status == 503
    assert mobile.dev_account(r, {"account": ""}) is None


def test_user_edit_audit_summary(monkeypatch):
    from zkdesk.gui import hr_pages
    r = mk(); r.add_user("admin", "a", PW, "admin", "*")
    uid = r.add_user("acct", "Accountant", "Acc-0Passw0rd", "accountant", perms.role_perms("accountant"))
    before = _row(r, "acct")
    after = dict(before, role="viewer", perms=perms.role_perms("viewer"), active=0)
    s = perms.change_summary(before, after)
    assert "accountant→viewer" in s and "نشط→موقوف" in s and "الصلاحيات" in s
    qa, w = _session(r, "admin")
    try:
        w.open("users"); pg = w.pages["users"]
        row = [i for i, u in enumerate(pg.rows) if u["username"] == "acct"][0]
        pg.t.setCurrentCell(row, 0)

        def fake_exec(self):
            self.active.setChecked(False); self.fn.setText("Acc X"); self.pw.setText("Zz9-Passw0rd-q"); self.pw2.setText("Zz9-Passw0rd-q")
            self.save(); return self.result()
        monkeypatch.setattr(hr_pages.UserDialog, "exec", fake_exec)
        pg.edit()
        assert _row(r, "acct")["active"] == 0
        txt = " ".join(str(x.get("action") or x.get("what") or x) for x in r.audit_list(20))
        assert "تعديل المستخدم acct" in txt and "نشط→موقوف" in txt and "كلمة المرور" in txt and "Zz9" not in txt
    finally:
        _done(w)
