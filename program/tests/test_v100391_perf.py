"""100.39.1 — فحص التعليق والسرعة: صفحة الموظفين، بناء الصفحات، تعبئة الجداول، مُرشّح الأحداث الواحد، وتطبيق الموظف
تحت الضغط (سلف وإجازات موظف واحد بدل كل الشركة، وكتابة «آخر ظهور» بس لما يتغيّر شي). حدود الوقت واسعة عمداً
حتى ما يفشل الاختبار على جهاز Windows بطيء — الهدف كشف الرجوع لـ O(n²) أو N+1، مش قياس دقيق."""
import os, sys, json, time, threading
from datetime import date, timedelta
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pytest
from zkdesk import attendance as A, mobile
from test_mobile import mk, emp_pair_call, emp_call


def _count_q(repo):
    """عدّاد استعلامات القاعدة (q/one/x) على هالمستودع."""
    n = [0]; db = repo.db
    for name in ("q", "one", "x"):
        f = getattr(db, name)

        def w(*a, _f=f, **k):
            n[0] += 1
            return _f(*a, **k)
        setattr(db, name, w)
    return n


def _people(repo, n=12):
    ids = []
    for i in range(1, n + 1):
        ids.append(repo.add_employee(code=str(i), name_ar="موظف %d" % i, salary_type="monthly", base_salary=600 + i, hourly_rate=4))
    m = date.today().strftime("%Y-%m")
    for i, eid in enumerate(ids):
        if i % 3 == 0:
            repo.add_loan(eid, 300, 50, m)
        if i % 2 == 0:
            d = date.today().replace(day=1)
            repo.add_leave(eid, "annual", d.isoformat(), (d + timedelta(days=1)).isoformat(), status="approved")
    return ids, m


# ------------------------------------------------------------------ تطبيق الموظف: نفس الأرقام بقراءة أقل
def test_loans_and_leave_map_for_one_employee_match_full():
    repo = mk(); ids, _m = _people(repo)
    full_l, full_m = repo.loans(), repo.leave_map()
    for eid in ids:
        assert repo.loans(eid) == [l for l in full_l if l["emp_id"] == eid]
        assert repo.leave_map(eid) == ({eid: full_m[eid]} if eid in full_m else {})


def test_month_all_single_employee_same_pay_and_shared_ctx_switch():
    repo = mk(); ids, m = _people(repo)
    full = {x["emp"]["id"]: x for x in A.month_all(repo, m)}
    for eid in ids:
        one = A.month_all(repo, m, eid)
        assert len(one) == 1 and one[0]["pay"] == full[eid]["pay"] and one[0]["s"] == full[eid]["s"]
    # سياق مشترك: موظف واحد أول، بعدين موظف تاني، بعدين الكل — لازم ما يضيع ولا سلفة ولا إجازة
    ctx = {}
    a = A.month_all(repo, m, ids[0], ctx=ctx); b = A.month_all(repo, m, ids[3], ctx=ctx); allx = A.month_all(repo, m, ctx=ctx)
    assert a[0]["pay"] == full[ids[0]]["pay"] and b[0]["pay"] == full[ids[3]]["pay"]
    assert {x["emp"]["id"]: x["pay"] for x in allx} == {k: v["pay"] for k, v in full.items()}


def test_touch_writes_devices_only_when_something_changed():
    repo = mk(); st = mobile.State(repo)
    eid = repo.add_employee(code="7", name_ar="سارة", hourly_rate=10, salary_type="hourly"); repo.set_employee_pin(eid, "4321")
    _, out = emp_pair_call(st, "7", "4321"); did, secret = out["emp_device_id"], out["secret"]
    writes = []; orig = repo.set_setting
    repo.set_setting = lambda k, v, *a, **kw: (writes.append(k) if k == "mobile_emp_devices" else None, orig(k, v, *a, **kw))[1]
    for _ in range(5):
        assert emp_call(st, did, secret, "POST", "/api/v1/checkin_status")[0] == 200
    assert writes.count("mobile_emp_devices") <= 2                     # أول طلب (+ لو قلبت الدقيقة)، مش 5
    d = st.emp_devices()[did]
    assert d["last_seen"] and d["ip"] == "192.168.1.9"
    emp_call(st, did, secret, "POST", "/api/v1/checkin_status", ip="192.168.1.10")   # عنوان جديد = كتابة فوراً
    assert st.emp_devices()[did]["ip"] == "192.168.1.10"


def test_mobile_endpoints_bounded_queries_and_concurrent_load():
    repo = mk(); st = mobile.State(repo); ids, _m = _people(repo, 30)
    devs = []
    for i, eid in enumerate(ids[:20]):
        repo.set_employee_pin(eid, "4321")
        s, out = emp_pair_call(st, str(i + 1), "4321", ip="192.168.7.%d" % (i + 2))
        assert s == 200, out
        devs.append((out["emp_device_id"], out["secret"], "192.168.7.%d" % (i + 2)))
    eps = ["/api/v1/checkin/home", "/api/v1/checkin_status", "/api/v1/checkin/month", "/api/v1/checkin/inbox",
           "/api/v1/checkin/leaves", "/api/v1/checkin/payslip"]
    for ep in eps:                                                   # تسخين (أول كتابة آخر ظهور)
        emp_call(st, *devs[0][:2], "POST", ep, ip=devs[0][2])
    n = _count_q(repo)
    for ep in eps:
        before = n[0]; s, _, _b = emp_call(st, *devs[0][:2], "POST", ep, ip=devs[0][2])
        assert s == 200 and n[0] - before < 150, (ep, n[0] - before)  # بلا N+1 على عدد الموظفين/السلف
    res, errs = [], []

    def go(k):
        did, sec, ip = devs[k % len(devs)]
        try:
            res.append(emp_call(st, did, sec, "POST", eps[k % len(eps)], ip=ip)[0])
        except Exception as e:                                       # pragma: no cover
            errs.append(repr(e))
    t = time.perf_counter()
    th = [threading.Thread(target=go, args=(k,)) for k in range(200)]
    [x.start() for x in th]; [x.join(60) for x in th]
    assert not errs and len(res) == 200 and set(res) == {200}
    assert time.perf_counter() - t < 30


# ------------------------------------------------------------------ واجهة
pytest.importorskip("PySide6")


def _qa():
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import theme
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    return qa


def test_fill_and_progressive_fill_put_every_row_and_cancel_old_chunks():
    from PySide6.QtWidgets import QTableWidget
    from zkdesk.gui import pages
    qa = _qa(); t = QTableWidget(0, 3)
    rows = [(i, "اسم %d" % i, None) for i in range(3000)]
    tm = time.perf_counter(); pages.fill(t, rows); assert time.perf_counter() - tm < 5
    assert t.rowCount() == 3000 and t.item(2999, 1).text() == "اسم 2999" and t.item(5, 2).text() == ""
    old = pages.SYNC; pages.SYNC = False
    try:
        pages.fill_progressive(t, rows, row_cb=lambda i: None, first=100, step=500)
        assert t.rowCount() == 3000 and t.item(99, 0).text() == "99"
        pages.fill(t, rows[:10])                                     # تعبئة جديدة قبل ما تخلص القديمة
        for _ in range(20):
            qa.processEvents()
        assert t.rowCount() == 10
        pages.fill_progressive(t, rows, first=100, step=500)
        end = time.time() + 10
        while (t.item(2999, 1) is None) and time.time() < end:
            qa.processEvents()
        assert t.item(2999, 1).text() == "اسم 2999"
    finally:
        pages.SYNC = old
    t.setSortingEnabled(True); pages.fill(t, [(10,), (9,), (100,)])
    t.sortItems(0); assert [t.item(i, 0).text() for i in range(3)] == ["9", "10", "100"]   # ترتيب عددي لسا شغّال


def test_single_app_event_filter_dispatches_activity_and_scroll_hooks():
    from PySide6.QtCore import QEvent, Qt
    from PySide6.QtGui import QKeyEvent
    from PySide6.QtWidgets import QApplication, QLabel, QScrollArea
    from zkdesk.gui import theme, scrollfx
    qa = _qa(); scrollfx.install(qa)
    hit = []

    class O:
        def f(self):
            hit.append(1)
    o = O(); theme.on_activity(o.f)
    lab = QLabel("x"); QApplication.sendEvent(lab, QKeyEvent(QEvent.KeyPress, Qt.Key_A, Qt.NoModifier))
    assert hit
    del o; QApplication.sendEvent(lab, QKeyEvent(QEvent.KeyPress, Qt.Key_A, Qt.NoModifier))   # مرجع ضعيف: ما بيعلق
    sa = QScrollArea(); sa.show(); qa.processEvents()
    assert sa.property("_scrollfx")                                  # أسهم التمرير لسا بتنركّب بلا مُرشّح خاص
    sa.hide(); sa.deleteLater()
    with theme.bulk():
        with theme.bulk():
            pass
    assert theme._BULK[0] == 0


def test_employees_page_filter_open_and_edit_are_fast_without_queries():
    from test_v100350 import _win, _close
    from PySide6.QtWidgets import QDialog
    qa, r, w = _win()
    try:
        for i in range(2, 400):
            r.add_employee(code=str(i), name_ar="موظف %d" % i, name_en="Emp %d" % i, phone="079%07d" % i)
        t = time.perf_counter(); w.open("employees"); qa.processEvents(); assert time.perf_counter() - t < 8
        pg = w.pages["employees"]
        assert w.stack.currentWidget().widget() is pg                 # الصفحة جوّا غلاف التمرير بمكانها
        n = _count_q(r)
        t = time.perf_counter()
        for q in ("م", "مو", "موظف 3", "Emp 39", "0790000012", ""):
            pg.q.setText(q); pg._apply_filter()
        assert time.perf_counter() - t < 6 and n[0] == 0               # البحث من الذاكرة، بلا استعلامات
        pg.q.setText("موظف 39"); pg._apply_filter()
        vis = [i for i in range(pg.t.rowCount()) if not pg.t.isRowHidden(i)]
        assert vis and all("39" in pg.t.item(i, 1).text() or "39" in pg.t.item(i, 0).text() or
                           any("39" in (pg.t.item(i, j).text() if pg.t.item(i, j) else "") for j in range(pg.t.columnCount())) for i in vis)
        pg.q.setText(""); pg._apply_filter()
        from zkdesk.gui.pages import EmployeeDialog
        old = QDialog.exec; QDialog.exec = lambda self: 0
        try:
            t = time.perf_counter(); d = EmployeeDialog(r, r.employees()[5]); assert time.perf_counter() - t < 8
            assert d.findChildren(QDialog) is not None
            d.deleteLater()
        finally:
            QDialog.exec = old
    finally:
        _close(w)


def test_devices_page_reads_employees_once_and_combos_use_brief_list():
    from test_v100350 import _win, _close
    qa, r, w = _win()
    try:
        for i in range(2, 60):
            r.add_employee(code=str(i), name_ar="موظف %d" % i, active=(0 if i % 10 == 0 else 1))
        brief = r.emp_brief()
        full = [e for e in r.employees() if e["active"]]
        assert [e["id"] for e in brief] == [e["id"] for e in full]
        assert all(b["name"] == (f["name_ar"] or f["name_en"] or f["code"]) for b, f in zip(brief, full))
        import traceback
        calls = []; orig = r.employees

        def spy(*a, **k):
            if any(f.name in ("refresh", "_fill_methods", "_meth_filter") and f.filename.endswith("pages.py") for f in traceback.extract_stack()):
                calls.append(1)
            return orig(*a, **k)
        r.employees = spy
        w.open("devices"); qa.processEvents()
        assert len(calls) <= 2                                       # بناء + فتح (كانت كل تعبئة لجدول الطرق تقرأهم من جديد)
        calls.clear(); w.pages["devices"].refresh(); assert len(calls) == 1
    finally:
        _close(w)


def test_every_page_opens_without_error_and_settles_fast():
    from test_v100350 import _win, _close
    qa, r, w = _win()
    try:
        for i in range(2, 120):
            r.add_employee(code=str(i), name_ar="موظف %d" % i)
        slow = []
        for k in list(w.index):
            t = time.perf_counter(); w.open(k); qa.processEvents(); dt = time.perf_counter() - t
            if dt > 10:
                slow.append((k, round(dt, 2)))
        assert not slow, slow
    finally:
        _close(w)
