"""لقطات حقيقية لواجهتي PySide6 (offscreen): python tools/shots_qt.py manager|desktop OUTDIR"""
import os, sys, tempfile
os.environ.setdefault("QT_QPA_PLATFORM", "windows" if sys.platform == "win32" else "offscreen")
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
mode, out = sys.argv[1], os.path.abspath(sys.argv[2]); os.makedirs(out, exist_ok=True)
from PySide6.QtWidgets import QApplication, QListWidget
from PySide6.QtGui import QFont
from PySide6.QtCore import Qt
app = QApplication([]); app.setLayoutDirection(Qt.RightToLeft); app.setFont(QFont("Segoe UI", 10))


def snap(w, name, size=None):
    if size:
        w.setMaximumSize(16777215, 16777215); w.setMinimumSize(0, 0); w.resize(*size)
        if hasattr(w, "exec"): w.setAttribute(Qt.WA_DontShowOnScreen, True)
    w.show(); app.processEvents(); app.processEvents()
    w.grab().save(os.path.join(out, name + ".png")); print("saved", name)


if mode == "manager":
    os.environ["ZKM_DATA_DIR"] = tempfile.mkdtemp()
    sys.path[:0] = [os.path.join(root, "manager"), os.path.join(root, "manager")]
    from datetime import date, timedelta
    from zkapp import licformat as lf
    from zkmanager import gui, store, telegram_bot, theme
    theme.apply(app)
    V = store.Vault(); V.create("Owner-Pass-12345"); gui.store_v = V; gui.BOT = telegram_bot.Bot(V)
    V.save_tg(token="", enabled=False, bot="OsamaZidanIT_bot", mode="ask", months=12, preset="standard")
    data = [("شركة النور للتجارة", "B43C-6AA1-8763", 365, "full"), ("مصنع الأمل", "A1B2-C3D4-E5F6", 20, "standard"),
            ("مكتب الريان", "0F1E-2D3C-4B5A", -10, "basic"), ("مدارس المستقبل", "1A2B-3C4D-5E6F", 200, "full")]
    for n, m, d, p in data:
        V.issue(None, n, m, date.today() + timedelta(days=d), lf.PRESETS[p][1], 100, 5, phone="059000000", email="info@example.com")
    w = gui.MainWindow(); w.resize(1180, 760)
    gui.BOT.pending["B43C-6AA1-8763"] = {"mid": "B43C-6AA1-8763", "chat": 1, "name": "x", "user": "u", "ts": ""}
    for k, n in (("home", "01_home"), ("new", "02_new_license"), ("customers", "03_customers"), ("tg", "05_telegram"), ("settings", "06_settings"), ("guide", "08_guide")):
        w.open(k); w.bg.cur = list(w.bg.tgt); snap(w, n, (1180, 760))
    snap(gui.CodesDialog(V.customers()[0]), "07_codes_dialog", (680, 600))
    snap(gui.PasswordDialog(first=True), "00_first_run_password", (460, 240))
elif mode == "doctor":
    sys.path.insert(0, os.path.join(root, "program"))
    from zkdesk.gui import theme
    from zkdoctor import checks as C, gui as dg
    theme.apply(app); td = tempfile.mkdtemp()
    x = C.Ctx(os.path.join(td, "app"), os.path.join(td, "bk")); os.makedirs(x.app_dir); os.makedirs(x.backups)
    open(os.path.join(x.app_dir, "conn.json"), "w").write("{broken"); open(os.path.join(x.backups, "ZK-auto-1.zkbak"), "wb").write(C.MAGIC + b"x" * 90); open(os.path.join(x.backups, "ZK-old.zkbak"), "wb").write(b"junk")
    x.tcp = lambda h, p, t=4: None; x.windows = True
    x.services = lambda: [("MSSQL$SQLEXPRESS", "STOPPED")]
    w = dg.Main(x); w._show(C.run_all(x)); w.bg.cur = list(w.bg.tgt); w.ring.shown = w.ring.v; snap(w, "01_doctor_problems", (1000, 760))
    for c in list(C.run_all(x)):
        if c.fix and not c.fix.startswith("start_sql"): C.apply_fix(c.fix, x)
    x.services = lambda: [("MSSQL$SQLEXPRESS", "RUNNING")]; w._show(C.run_all(x)); w.ring.shown = w.ring.v; snap(w, "02_doctor_after_fix", (1000, 760))
else:
    os.environ["ZK_DATA_DIR"] = tempfile.mkdtemp()
    sys.path.insert(0, os.path.join(root, "program"))
    from zkdesk import schema
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    from zkdesk.gui import app as gui
    from datetime import date, datetime, timedelta
    from zkdesk.gui import hr_pages, pages, theme
    theme.apply(app); pages.SYNC = True
    class FakeLic:
        info = {"features": ["hr", "payroll", "devices"], "name": "شركة النور", "exp": None}
        def limits(self): return (100, 5)
        def has(self, f): return True
    db = Db.sqlite(); schema.create(db); repo = Repo(db, bytes(range(32)))
    for d, m in (("المحاسبة", "سامر"), ("المبيعات", "هدى"), ("المستودع", "خالد")): repo.add_department(d, manager=m)
    sa = repo.add_shift("صباحية"); sb = repo.add_shift("مسائية", "14:00", "22:00")
    pid = repo.save_pattern(None, "3 صباحي / 3 مسائي / يومان راحة", [sa, sa, sa, sb, sb, sb, 0, 0])
    names = (("أحمد خالد", "0591111111", "محاسب", 1, "hourly", 22), ("سارة محمود", "0592222222", "مسؤولة مبيعات", 2, "monthly", 2600), ("محمد علي", "0593333333", "أمين مستودع", 3, "hourly", 18),
             ("ليلى حسن", "0594444444", "سكرتيرة", 1, "monthly", 2200), ("يوسف نبيل", "0595555555", "مندوب", 2, "hourly", 20), ("هنادي سامي", "0596666666", "محاسبة", 1, "monthly", 3000))
    import random; random.seed(7)
    start0 = (date.today() - timedelta(days=45)).isoformat()
    for i, (n, ph, job, dep, st, pay) in enumerate(names, 1):
        rot = i in (3, 5)
        repo.add_employee(code=str(i), name_ar=n, phone=ph, job_title=job, dept_id=dep, shift_id=sa, salary_type=st, hourly_rate=pay if st == "hourly" else 0, base_salary=pay if st == "monthly" else 0,
                          allowances=100, hire_date="2024-03-01", ot_rate=30 if i == 1 else 0, pattern_id=pid if rot else None, pattern_start=start0 if rot else "")
    repo.save_device(None, "بوابة الدخول الرئيسية", "192.168.1.201"); repo.save_device(None, "مدخل المستودع", "192.168.1.202"); repo.mark_synced(1, "CKPA2133700012")
    repo.save_device(None, "جهاز الاستقبال (Hikvision)", "192.168.1.210", 80, brand="hikvision", http_user="admin")
    import zkdesk.attendance as AT
    emps = {e["code"]: e for e in repo.employees()}; shifts = {s["id"]: s for s in repo.shifts()}; pats = {p["id"]: p for p in repo.patterns()}
    today = date.today(); rows = []
    for back in range(0, 62):
        d = today - timedelta(days=back)
        for code, e in emps.items():
            sh = AT.resolver(e, shifts, pats, shifts[sa])(d)
            if sh is None or (e["pattern_id"] is None and d.weekday() in (4, 5)): continue
            if random.random() < 0.06 and back: continue
            st, en = (int(x) for x in sh["start_t"].split(":")[0:1] + [0]), 0
            inn = datetime(d.year, d.month, d.day, int(sh["start_t"][:2]), 0) + timedelta(minutes=random.choice([-10, -3, 0, 4, 9, 25, 40]))
            outt = datetime(d.year, d.month, d.day, int(sh["end_t"][:2]), 0) + timedelta(minutes=random.choice([-30, 0, 5, 20, 60, 90]))
            if back == 0 and outt > datetime.now(): outt = None
            rows.append((code, inn.strftime("%Y-%m-%d %H:%M:%S"), 0, 0))
            if outt: rows.append((code, outt.strftime("%Y-%m-%d %H:%M:%S"), 0, 1))
    repo.add_punches(1, rows)
    prev = (today.replace(day=1) - timedelta(days=1)).strftime("%Y-%m"); cur = today.strftime("%Y-%m")
    repo.add_leave(2, "annual", (today + timedelta(days=3)).isoformat(), (today + timedelta(days=9)).isoformat(), "سفر", "approved", "admin")
    repo.add_leave(4, "sick", today.isoformat(), today.isoformat(), "مراجعة طبيب", "approved", "admin")
    repo.add_leave(1, "emergency", (today + timedelta(days=12)).isoformat(), (today + timedelta(days=13)).isoformat(), "ظرف عائلي")
    repo.add_leave(3, "unpaid", (today - timedelta(days=5)).isoformat(), (today - timedelta(days=4)).isoformat(), "", "approved", "admin")
    repo.add_loan(3, 1200, 200, cur, "سلفة طارئة"); repo.add_loan(5, 600, 150, prev, "")
    repo.add_adjustment(1, cur, "overtime", 5 * 30, 5, "جرد نهاية الشهر"); repo.add_adjustment(2, cur, "bonus", 150, 0, "إنجاز مبيعات"); repo.add_adjustment(4, cur, "deduction", 40, 0, "تلف عهدة")
    repo.set_setting("ins_pct", 7); repo.set_setting("tax_pct", 5)
    from zkdesk import perms
    repo.add_user("admin", "أسامة زيدان", "Str0ng-Passw0rd!x", "admin", "*"); repo.add_user("hr.noor", "نور (موارد بشرية)", "Another-Str0ng-1!zz", "hr", perms.role_perms("hr"))
    repo.add_user("acc.sami", "سامي (محاسب)", "Another-Str0ng-1!yy", "accountant", perms.role_perms("accountant")); repo.add_user("view.guest", "ضيف", "Another-Str0ng-1!xx", "viewer", perms.role_perms("viewer"))
    for what in ("تسجيل دخول", "إضافة موظف", "اعتماد إجازة #1", "تصدير كشف رواتب %s" % prev, "تعديل الموظف 3", "إضافة بند رواتب"): repo.audit("admin", what)
    # بيانات تجريبية للميزات الجديدة: شعار وبيانات شركة، طلب سلفة، مناسبات
    from PySide6.QtGui import QPixmap, QPainter, QColor
    from zkdesk import hrx
    from zkdesk.mobile import data_dir as mobile_data_dir
    logo = QPixmap(220, 220); logo.fill(Qt.transparent); lp = QPainter(logo); lp.setRenderHint(QPainter.Antialiasing)
    lp.setPen(Qt.NoPen); lp.setBrush(QColor("#0F766E")); lp.drawEllipse(6, 6, 208, 208)
    lp.setPen(QColor("white")); lf_ = QFont("Segoe UI"); lf_.setPixelSize(110); lf_.setBold(True); lp.setFont(lf_); lp.drawText(logo.rect(), Qt.AlignCenter, "ن"); lp.end()
    logo.save(os.path.join(mobile_data_dir(), "company_logo.png"), "PNG")
    for k, v in (("company_name", "شركة النور للتجارة"), ("company_address", "غزة — شارع تجريبي"), ("company_phone", "059-000-0000"), ("company_email", "info@example.com")):
        repo.set_setting(k, v)
    for i, e in enumerate(repo.employees()[:2]):
        repo.update_employee(e["id"], birth_date=(date.today() + timedelta(days=i * 3)).replace(year=1992).isoformat())
    hrx.add_loan_request(repo, repo.employees()[1]["id"], 900, 3, "قسط جامعة")
    pages.set_active_repo(repo)
    admin = {"id": 1, "username": "admin", "full_name": "أسامة زيدان", "role": "admin", "perms": "*"}
    w = gui.MainWindow(repo, FakeLic(), admin); w.resize(1320, 840)
    def go(key, name):
        w.open(key); w.bg.cur = list(w.bg.tgt); w.bg.t = 3.0 + len(name) * 0.7; app.processEvents(); snap(w, name, (1320, 840))
    go("home", "01_home")
    for i, k in enumerate(("employees", "departments", "shifts", "leaves", "loans", "adjust", "devices", "reports", "payroll", "rules", "users", "audit", "license", "backup", "guide", "auto", "attsearch", "schedule", "files", "letters", "warnings", "custody", "reviews", "eos", "charts", "followup"), 2):
        if k == "reports": w.page("reports").m.setCurrentIndex(1)
        if k == "payroll": w.page("payroll").m.setCurrentIndex(1)
        go(k, "%02d_%s" % (i, k))
    w.page("reports").m.setCurrentIndex(1); w.page("reports").e.setCurrentIndex(3); go("reports", "20_report_rotation")
    w.page("payroll").m.setCurrentIndex(1); go("payroll", "21_payroll_now")
    dv = w.page("devices"); dv.log_box.setPlainText("✅ نتيجة الفحص:\n   ✔ الوصول للشبكة: المنفذ 4370 مفتوح\n   ✔ الاتصال بالجهاز: تم الاتصال بنجاح\n   ✔ ساعة الجهاز: فرق 2 ثانية\n✅ تم: 128 بصمة جديدة من 340"); go("devices", "22_devices_log")
    for k, n in (("home", "50_laptop_home"), ("employees", "51_laptop_employees"), ("devices", "52_laptop_devices")):
        w.open(k); w.resize(1366, 720); app.processEvents(); snap(w, n, (1366, 720)); print(n, "size", w.width(), w.height())
    snap(gui.EmployeeDialog(repo, repo.employees()[2]), "30_employee_dialog", (600, 560))
    d = gui.EmployeeDialog(repo, repo.employees()[2]); d.findChild(gui.QWidget); tabs = d.findChildren(gui.QWidget)[0]
    snap(pages.PatternEditor(repo, repo.patterns()[0]), "31_pattern_editor", (520, 600))
    snap(hr_pages.UserDialog(repo, repo.users()[1]), "32_user_dialog", (640, 720))
    snap(hr_pages.AdjustDialog(repo, cur), "33_adjust_dialog", (460, 380))
    snap(hr_pages.LeaveDialog(repo, True), "34_leave_dialog", (440, 340))
    snap(pages.ShiftDialog(repo.shifts()[1]), "35_shift_dialog", (440, 520))
    dd = pages.DeviceDialog(repo, repo.devices()[0]); dd.res.setText("✅ <b>الوصول للشبكة</b>: المنفذ 4370 على 192.168.1.201 مفتوح (12 ms)<br>✅ <b>الاتصال بالجهاز</b>: تم الاتصال بنجاح<br>✅ <b>معلومات الجهاز</b>: الاسم: F18 | السيريال: CKPA2133700012<br>✅ <b>ساعة الجهاز</b>: فرق 2 ثانية"); snap(dd, "36_device_dialog", (460, 440))
    # جهاز جديد بالنوع الافتراضي ZKTeco (رقم سري) قبل أي اختيار
    dd_new = pages.DeviceDialog(repo); snap(dd_new, "36a_device_dialog_new_zkteco", (460, 440))
    # نفس نافذة الإضافة بعد اختيار "Hikvision" من قائمة نوع الجهاز — تتبدّل الحقول لاسم مستخدم/كلمة مرور
    dd_new_hik = pages.DeviceDialog(repo); dd_new_hik.brand.setCurrentIndex(1); dd_new_hik._sync_brand(); app.processEvents()
    snap(dd_new_hik, "36b_device_dialog_new_hikvision", (460, 440))
    # تعديل جهاز Hikvision محفوظ مسبقاً: يفتح مباشرة على نوعه وبياناته الصحيحة
    hik_dev = next(d for d in repo.devices() if d["brand"] == "hikvision")
    dd_edit_hik = pages.DeviceDialog(repo, hik_dev); dd_edit_hik.res.setText("✅ <b>الاتصال بالجهاز</b>: تم الاتصال بنجاح<br>✅ <b>معلومات الجهاز</b>: الاسم: DS-K1T341 | الموديل: DS-K1T341 | السيريال: HIK2024001")
    snap(dd_edit_hik, "36c_device_dialog_edit_hikvision", (460, 440))
    snap(pages.EmployeeCardDialog(repo, repo.employees()[0], True), "37_employee_card", (760, 560))
    snap(gui.UnlockDialog(True), "40_unlock_first"); snap(gui.UnlockDialog(False), "40b_unlock"); snap(gui.ActivateDialog(type("L", (), {})()), "42_activate"); snap(gui.BackupPwDialog(), "43_backup_pw")
    snap(gui.LoginDialog(db, False), "41_login_dialog")
    # إعادة تصميم الجولة الثالثة
    w.resize(1366, 720)
    ap_ = w.page("attsearch")
    w.open("attsearch"); snap(w, "100_attsearch_all", (1366, 720))
    ap_.search.setText("2"); ap_._timer.stop(); ap_.set_kind("detail"); snap(w, "101_attsearch_one", (1366, 720))
    ap_.search.setText(""); ap_.set_scope("group"); ap_.checked = {1, 3}; ap_._fill_list(); ap_.set_kind("summary"); snap(w, "102_attsearch_group", (1366, 720))
    w.open("payroll"); snap(w, "103_payroll", (1366, 720))
    lo = w.page("payroll").loading; pages.SYNC = False; lo.start("جارٍ تحميل بيانات الرواتب ..."); pages.SYNC = True; snap(w, "104_loading", (1366, 720)); lo.stop()
    w.open("status"); snap(w, "105_status", (1366, 720))
    w.open("mobile"); w.page("mobile").show_side(1); snap(w, "106_mobile_employees", (1366, 720)); w.page("mobile").show_side(0); snap(w, "107_mobile_manager", (1366, 720))
    snap(pages.EmployeeCardDialog(repo, repo.employees()[0], True), "108_employee_card", (700, 500))
    from zkdesk.gui import updateprompt
    from PySide6.QtGui import QColor, QPainter
    w.open("home")
    up = updateprompt.UpdatePrompt(w, repo, {"version": "10.1.0", "notes": "مثال: تحسينات وإصلاحات."}, "10.0.0")
    up.show(); app.processEvents(); up.adjustSize(); app.processEvents()
    base = w.grab(); dim = QPainter(base); dim.fillRect(base.rect(), QColor(15, 23, 42, 110))
    pm = up.grab(); dim.drawPixmap((base.width() - pm.width()) // 2, (base.height() - pm.height()) // 2, pm); dim.end()
    base.save(os.path.join(out, "109_update_prompt.png")); up.close()
    w.page("mobile").show_side(1)
    for k in ("attsearch", "payroll", "status", "mobile"):
        sc = w.stack.widget(w.index[k]); w.open(k); app.processEvents()
        print("scroll", k, "v", sc.verticalScrollBar().maximum(), "h", sc.horizontalScrollBar().maximum(), "window", w.width(), w.height())
    # الوضع الليلي
    repo.set_setting("dark_mode", "1"); theme.apply(app, True)
    nw = gui.MainWindow(repo, FakeLic(), admin); nw.resize(1366, 720)
    def night(key, name):
        nw.open(key); nw.bg.cur = list(nw.bg.tgt); app.processEvents(); snap(nw, name, (1366, 720))
    for i, k in enumerate(("home", "employees", "payroll", "attsearch", "status", "mobile", "leaves", "devices", "reports", "charts", "letters", "schedule", "rules", "users", "backup", "guide", "loans", "shifts", "company", "update", "followup", "auto", "gates", "help")):
        if k in nw.index:
            if k == "payroll": nw.page("payroll").m.setCurrentIndex(1)
            night(k, "N%02d_%s" % (i, k))
    for name, dlg, size in (("N30_card", pages.EmployeeCardDialog(repo, repo.employees()[0], True), (700, 500)),
                            ("N31_employee_dialog", gui.EmployeeDialog(repo, repo.employees()[2]), (600, 560)),
                            ("N32_leave_dialog", hr_pages.LeaveDialog(repo, True), (440, 340)),
                            ("N33_device_dialog", pages.DeviceDialog(repo, repo.devices()[0]), (460, 440))):
        snap(dlg, name, size)
    nw.open("home"); up2 = updateprompt.UpdatePrompt(nw, repo, {"version": "10.1.0", "notes": "مثال: تحسينات وإصلاحات."}, "10.0.0")
    up2.show(); app.processEvents(); up2.adjustSize(); app.processEvents()
    base = nw.grab(); dim = QPainter(base); dim.fillRect(base.rect(), QColor(0, 0, 0, 130))
    pm = up2.grab(); dim.drawPixmap((base.width() - pm.width()) // 2, (base.height() - pm.height()) // 2, pm); dim.end()
    base.save(os.path.join(out, "N34_update_prompt.png")); up2.close(); nw.close()
    repo.set_setting("dark_mode", "0"); theme.apply(app, False)
    w.open("home"); app.processEvents(); snap(w, "110_light_again", (1366, 720))
    # الإصدار 10.1
    from zkdesk import holidays_ps
    from zkdesk.gui import hrplus
    holidays_ps.sync(repo, use_net=False)
    fri = next(today - timedelta(days=k) for k in range(7, 20) if (today - timedelta(days=k)).weekday() == 4)
    reg = next(today - timedelta(days=k) for k in range(2, 12) if (today - timedelta(days=k)).weekday() not in (4, 5))
    repo.add_punches(0, [("2", fri.isoformat() + " 08:07:00", 0, 0), ("2", fri.isoformat() + " 16:09:00", 0, 1), ("1", fri.isoformat() + " 09:03:00", 0, 0),
                         ("4", reg.isoformat() + " 18:41:00", 0, 1)], "manual")
    for k in range(1, 6):
        dd = today - timedelta(days=k)
        if dd.weekday() not in (4, 5):
            repo.add_punches(2, [("1", dd.isoformat() + " 16:41:00", 0, 1)])
    repo.save_contract(None, emp_id=1, no="C-2026-001", kind="غير محدد المدة", start_d="2024-03-01", salary=2200, body=hrplus.contract_text(repo, repo.employees()[0], "غير محدد المدة", "2024-03-01", "", 2200))
    repo.set_setting("company_name", "شركة النور للتجارة"); repo.set_setting("company_address", "رام الله — شارع الإرسال"); repo.set_setting("company_phone", "0599000000")
    snap(pages.ShiftDialog(repo.shifts()[1]), "P01_shift_dialog", (460, 640))
    snap(pages.HolidaysDialog(repo), "P02_holidays_dialog", (560, 560))
    snap(pages.EmployeeDialog(repo, None), "P03_new_employee", (900, 620))
    ed2 = pages.EmployeeDialog(repo, repo.employees()[2]); ed2.show(); app.processEvents()
    nav = ed2.findChild(QListWidget, "empnav"); nav.setCurrentRow(1); snap(ed2, "P04_employee_work_tab", (900, 620))
    # 10.3: كل تبويبات نافذة الموظف الموسّعة + صفحة الموظفين المضغوطة بألوان البصمة
    ed3 = pages.EmployeeDialog(repo, repo.employees()[0]); ed3.show(); app.processEvents()
    nav3 = ed3.findChild(QListWidget, "empnav")
    for i in range(nav3.count()):
        nav3.setCurrentRow(i); app.processEvents(); snap(ed3, "R%02d_emp_tab" % (i + 1), (1290, 860))
    import time as _t
    w.resize(1366, 760); w.open("employees")
    for _ in range(60):
        app.processEvents(); _t.sleep(0.05)
    snap(w, "R20_employees_compact", (1366, 760))
    # --- 10.4: إعدادات قاعدة البيانات + نافذة المستخدم الموسّعة
    try:
        w.open("dbsettings"); dbp = w.page("dbsettings"); app.processEvents()
        snap(w, "S01_dbsettings_locked", (1366, 760))
        import time as _tt; dbp._until = _tt.time() + 300; dbp.gate.hide(); dbp.box.show(); dbp.refresh(); app.processEvents(); snap(w, "S02_dbsettings_open", (1366, 900))
    except Exception as ex_:
        print("dbsettings shot failed:", ex_)

    # --- فحص أداء البحث مع 2500 موظف (طلب: البرنامج يعلق عند البحث)
    try:
        import time as _bt
        for i_ in range(100, 2600):
            repo.add_employee(code=str(i_), name_ar="موظف رقم %d" % i_, phone="059%07d" % i_, job_title="محاسب")
        w.open("employees"); ep_ = w.page("employees")
        for _ in range(80):
            app.processEvents(); _bt.sleep(0.05)
        for txt in ("1", "12", "موظف رقم 2", "zzz", ""):
            ep_.q.blockSignals(True); ep_.q.setText(txt); ep_.q.blockSignals(False)
            t0 = _bt.time(); ep_._apply_filter(); app.processEvents()
            print("BENCH employees filter %-12s rows=%d  %.0f ms" % (ascii(txt), len(ep_.rows), (_bt.time() - t0) * 1000))
        w.open("payroll"); pp_ = w.page("payroll")
        for _ in range(80):
            app.processEvents(); _bt.sleep(0.05)
        for txt in ("1", "موظف رقم 2", ""):
            pp_.q.blockSignals(True); pp_.q.setText(txt); pp_.q.blockSignals(False)
            t0 = _bt.time(); pp_._filter(); app.processEvents()
            print("BENCH payroll filter %-12s %.0f ms" % (ascii(txt), (_bt.time() - t0) * 1000))
        t0 = _bt.time(); w.gsearch.setText("موظف رقم 77"); w._global_search()
        for _ in range(60):
            app.processEvents(); _bt.sleep(0.03)
        print("BENCH global search %.0f ms (non-blocking path)" % ((_bt.time() - t0) * 1000))
    except Exception as ex_:
        import traceback; traceback.print_exc(); print("BENCH failed:", ex_)
    from zkdesk.gui import hr_pages as _hp
    ud = _hp.UserDialog(repo); snap(ud, "S03_user_dialog", (760, 900))
    mo = today.replace(day=1)
    snap(hrplus.EmployeeReportDialog(w, repo, repo.employees()[0], mo, today), "P05_employee_report", (1100, 720))
    rp_ = w.page("reports"); w.open("reports"); rp_.e.setCurrentIndex(1); snap(w, "P06_reports_colors", (1366, 720))
    rp_.e.setCurrentIndex(0); snap(w, "P07_reports_summary", (1366, 720))
    ap_.search.setText(""); ap_.set_scope("all"); ap_.set_kind("log"); w.open("attsearch"); snap(w, "P08_devices_colors", (1366, 720))
    pyp = w.page("payroll"); w.open("payroll"); pyp.t.selectRow(0); pyp.t.selectRow(1); pyp._filter(); snap(w, "P09_payroll_select", (1366, 720))
    w.open("contracts"); w.page("contracts").refresh(); snap(w, "P10_contracts", (1366, 720))
    snap(hrplus.ContractDialog(repo, repo.contracts()[0]), "P11_contract_dialog", (780, 760))
    from PySide6.QtCore import QDate
    ap_.set_scope("all"); ap_.set_kind("detail"); ap_._timer.stop(); w.open("attsearch")
    for nm, dd in (("P13_manual_colors_friday", fri), ("P14_manual_colors_exit", reg)):
        for wd in (ap_.d1, ap_.d2): wd.blockSignals(True); wd.setDate(QDate(dd.year, dd.month, dd.day)); wd.blockSignals(False)
        ap_.reload(); snap(w, nm, (1366, 720))
    snap(hrplus.ImageView(w, "كشف", hrplus.render_image(pages._table_html("تقرير تجريبي", ["أ", "ب"], [(1, 2), (3, 4)])), "x"), "P12_image_view", (900, 520))
    # 10.2
    from zkdesk import i18n
    w.open("reportdesign"); snap(w, "Q01_report_design", (1366, 820))
    rd = w.page("reportdesign")
    w.open("contactus"); snap(w, "Q02_contact", (1366, 720))
    w.open("attsearch"); snap(w, "Q10_att_checks", (1366, 720))
    pr_ = w.page("payroll"); pr_.rng.on.setChecked(True); w.open("payroll"); snap(w, "Q11_payroll_range", (1366, 720)); pr_.rng.on.setChecked(False)
    w.open("employees"); w.page("employees").t.selectRow(0); w.page("employees").t.selectRow(1); snap(w, "Q03_numbered_select", (1366, 720))
    i18n.set_lang("en"); i18n.install_auto(app)
    from zkdesk.gui import hr_pages
    i18n.set_lang("ar")
    w.open("help"); hp = w.page("help"); hp.lst.setCurrentRow(7); snap(w, "Q06_help_images", (1366, 820))
    ad = hr_pages.AdjustDialog(repo, today.strftime("%Y-%m")); ad.multi = [1, 2]; ad.pick_many = lambda: None; snap(ad, "Q07_adjust_multi", (480, 460))
    repo.set_setting("emp_groups", '{"المبيعات": [1, 2]}')
    snap(hrplus.EmployeePickerDialog(w, repo, [1, 2]), "Q08_picker", (420, 580))
    snap(hr_pages.LeaveDialog(repo, True), "Q09_leave_multi", (460, 480))
    i18n.set_lang("en")
    w.open("payroll"); snap(w, "Q05_english", (1366, 720))
    # الميزات الجديدة ومستندات PDF
    from zkdesk.gui import more, pdf
    from zkdesk import mobile
    snap(more.committed_dialog(w, repo), "60_committed", (640, 440))
    snap(more.occasions_dialog(w, repo), "61_occasions", (640, 440))
    snap(more.loan_requests_dialog(w, repo, "admin"), "62_loan_requests", (680, 440))
    snap(more.week_dialog(w, repo, repo.employees()[1]), "63_week_dialog", (460, 280))
    from PySide6.QtPdf import QPdfDocument
    from PySide6.QtCore import QSize
    from PySide6.QtGui import QImage
    def pdf_png(name, html, landscape=False):
        path = os.path.join(out, name + ".pdf"); pdf.write(path, html, landscape)
        doc = QPdfDocument(None); doc.load(path)
        for i in range(doc.pageCount()):
            pt = doc.pagePointSize(i); img = doc.render(i, QSize(int(pt.width() * 1.7), int(pt.height() * 1.7)))
            bg = QImage(img.size(), QImage.Format_RGB32); bg.fill(QColor("white")); bp = QPainter(bg); bp.drawImage(0, 0, img); bp.end()
            bg.save(os.path.join(out, "%s_p%d.png" % (name, i + 1))); print("pdf", name, "page", i + 1, "of", doc.pageCount())
    month = AT.month_all(repo, prev)
    pdf_png("70_slip_month", pages.slip_html(prev, month[1]))
    pdf_png("71_slip_week", more.week_html(hrx.week_pay(repo, repo.employees()[0], hrx.week_start(today - timedelta(days=7)))))
    w.dash.refresh(); pdf_png("72_daily", more.daily_html(w.dash.rows))
    pdf_png("73_report", pages._table_html("كشف رواتب تجريبي", ["الرقم", "الموظف", "أيام الحضور", "الصافي"], [[x["emp"]["code"], x["emp"]["name"], x["s"]["present"], "%.2f" % x["pay"]["net"]] for x in month]))
    pdf_png("74_letter", pdf.letter(hrx.letter_html("salary", repo.employees()[1], "شركة النور للتجارة")))
    from zkdesk import export
    export.to_xlsx(os.path.join(out, "90_payroll.xlsx"), ["الرقم", "الموظف", "أيام الحضور", "الغياب", "الصافي"],
                   [[x["emp"]["code"], x["emp"]["name"], x["s"]["present"], x["s"]["absent"], "%.2f" % x["pay"]["net"]] for x in month]
                   + [["", "الإجمالي", "", "", "%.2f" % sum(x["pay"]["net"] for x in month)]], "كشف الرواتب " + prev, pdf.company())
    url = "https://192.168.1.10:8787/checkin"; qr = os.path.join(out, "qr.png"); more.qr_image(url, 600).save(qr, "PNG")
    pdf_png("75_qr_poster", more.qr_poster_html(url, qr))
    # صفحة الحضور على الجوال
    try:
        from playwright.sync_api import sync_playwright
        from pathlib import Path
        page_file = Path(out, "checkin.html"); page_file.write_text(mobile.CHECKIN_PAGE, encoding="utf-8")
        with sync_playwright() as pw:
            br = pw.chromium.launch(); pg = br.new_page(viewport={"width": 390, "height": 760})
            pg.goto(page_file.as_uri()); pg.wait_for_timeout(600); pg.screenshot(path=os.path.join(out, "80_checkin_first.png"))
            for fn, nm in (("screenMain()", "81_checkin_main"), ("screenLoan()", "82_checkin_loan")):
                pg.evaluate(fn); pg.wait_for_timeout(400); pg.screenshot(path=os.path.join(out, nm + ".png"))
            br.close()
    except Exception as ex:
        print("checkin shots failed:", ex)
    # متحرك: إطارات للخلفية
    w.open("home"); w.bg.cur = list(w.bg.tgt); import os as _o; _o.makedirs(os.path.join(out, "anim"), exist_ok=True)
    for k in range(30):
        w.bg.t += 0.085; app.processEvents(); w.grab().scaled(880, 560, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).save(os.path.join(out, "anim", "f%02d.png" % k))
    for k, key in enumerate(("leaves", "payroll", "users", "devices")):
        w.open(key)
        for j in range(8):
            w.bg.cur = [QColorLerp(a, b, 0.12 * (j + 1)) for a, b in zip(w.bg.cur, w.bg.tgt)] if False else w.bg.cur
            w.bg.tick() if hasattr(w.bg, "tick") else None; w.bg.t += 0.1; app.processEvents()
        w.bg.cur = list(w.bg.tgt); w.bg.t += 0.2; app.processEvents(); w.grab().scaled(880, 560, Qt.IgnoreAspectRatio, Qt.SmoothTransformation).save(os.path.join(out, "anim", "t%d.png" % k))
