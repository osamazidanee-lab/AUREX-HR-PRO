"""مخطط الجداول (المرحلة 1) بصيغتين: T-SQL للإنتاج وSQLite للاختبار. التحديثات عبر قائمة هجرات مرقّمة."""

_COMMON_COLS = {
    "meta": "k NVARCHAR(100) PRIMARY KEY, v NVARCHAR(MAX) NOT NULL",
}

MSSQL = [
    """IF OBJECT_ID('meta') IS NULL CREATE TABLE meta(k NVARCHAR(100) PRIMARY KEY, v NVARCHAR(MAX) NOT NULL)""",
    """IF OBJECT_ID('users') IS NULL CREATE TABLE users(
        id INT IDENTITY PRIMARY KEY, username NVARCHAR(60) NOT NULL UNIQUE, full_name NVARCHAR(120) NOT NULL DEFAULT '',
        pass_hash NVARCHAR(400) NOT NULL, role NVARCHAR(20) NOT NULL DEFAULT 'viewer', perms NVARCHAR(400) NOT NULL DEFAULT '',
        active BIT NOT NULL DEFAULT 1, created NVARCHAR(20) NOT NULL DEFAULT '', last_login NVARCHAR(20) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('departments') IS NULL CREATE TABLE departments(
        id INT IDENTITY PRIMARY KEY, name_ar NVARCHAR(120) NOT NULL UNIQUE, name_en NVARCHAR(120) NOT NULL DEFAULT '', manager NVARCHAR(120) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('shifts') IS NULL CREATE TABLE shifts(
        id INT IDENTITY PRIMARY KEY, name NVARCHAR(120) NOT NULL, start_t NVARCHAR(5) NOT NULL DEFAULT '08:00', end_t NVARCHAR(5) NOT NULL DEFAULT '16:00',
        grace_min INT NOT NULL DEFAULT 10, break_min INT NOT NULL DEFAULT 0, ot_mult FLOAT NOT NULL DEFAULT 1.5,
        weekend NVARCHAR(20) NOT NULL DEFAULT '4,5', active BIT NOT NULL DEFAULT 1)""",
    """IF OBJECT_ID('employees') IS NULL CREATE TABLE employees(
        id INT IDENTITY PRIMARY KEY, code NVARCHAR(30) NOT NULL UNIQUE, name_ar NVARCHAR(120) NOT NULL DEFAULT '', name_en NVARCHAR(120) NOT NULL DEFAULT '',
        dept_id INT NULL REFERENCES departments(id) ON DELETE SET NULL, job_title NVARCHAR(120) NOT NULL DEFAULT '',
        shift_id INT NULL REFERENCES shifts(id) ON DELETE SET NULL, hire_date NVARCHAR(10) NOT NULL DEFAULT '',
        salary_type NVARCHAR(10) NOT NULL DEFAULT 'hourly',
        phone NVARCHAR(500) NOT NULL DEFAULT '', national_id NVARCHAR(500) NOT NULL DEFAULT '', email NVARCHAR(500) NOT NULL DEFAULT '',
        hourly_rate NVARCHAR(200) NOT NULL DEFAULT '', base_salary NVARCHAR(200) NOT NULL DEFAULT '', allowances NVARCHAR(200) NOT NULL DEFAULT '',
        auth_methods NVARCHAR(100) NOT NULL DEFAULT 'finger,palm,password,card,face', card_no NVARCHAR(40) NOT NULL DEFAULT '',
        device_uid INT NOT NULL DEFAULT 0, notes NVARCHAR(MAX) NOT NULL DEFAULT '', active BIT NOT NULL DEFAULT 1)""",
    """IF OBJECT_ID('devices') IS NULL CREATE TABLE devices(
        id INT IDENTITY PRIMARY KEY, name NVARCHAR(120) NOT NULL, ip NVARCHAR(60) NOT NULL, port INT NOT NULL DEFAULT 4370,
        password INT NOT NULL DEFAULT 0, serial NVARCHAR(60) NOT NULL DEFAULT '', last_sync NVARCHAR(20) NOT NULL DEFAULT '', active BIT NOT NULL DEFAULT 1)""",
    """IF OBJECT_ID('punches') IS NULL CREATE TABLE punches(
        id INT IDENTITY PRIMARY KEY, device_id INT NOT NULL DEFAULT 0, code NVARCHAR(30) NOT NULL, ts NVARCHAR(19) NOT NULL,
        status INT NOT NULL DEFAULT 0, punch INT NOT NULL DEFAULT 0, source NVARCHAR(30) NOT NULL DEFAULT 'sync')""",
    # 100.37.1: «manager-mobile» و«mobile-offline» (14 حرف) ما كانت تنحفظ على SQL Server (العمود 10 أحرف) — بصمة المدير
    # اليدوية من الجوال وكل بصمة جوال بدون نت كانت تفشل بوضع الشبكة. توسيع العمود (القواعد القديمة مرة وحدة).
    """IF COL_LENGTH('punches','source')<60 ALTER TABLE punches ALTER COLUMN source NVARCHAR(30) NOT NULL""",
    """IF OBJECT_ID('punches_archive') IS NOT NULL AND COL_LENGTH('punches_archive','source')<60 ALTER TABLE punches_archive ALTER COLUMN source NVARCHAR(30) NOT NULL""",
    """IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name='ux_punch') CREATE UNIQUE INDEX ux_punch ON punches(device_id, code, ts)""",
    """IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name='ix_punch_ts') CREATE INDEX ix_punch_ts ON punches(ts)""",
    # 10.9.0: بحث البصمات برقم الموظف (ملف الموظف، آخر بصمة، الحذف، طرق التحقق) كان يمسح الجدول كله
    """IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name='ix_punch_code_ts') CREATE INDEX ix_punch_code_ts ON punches(code, ts)""",
    """IF OBJECT_ID('contracts') IS NULL CREATE TABLE contracts(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL, no NVARCHAR(40) NOT NULL DEFAULT '', kind NVARCHAR(40) NOT NULL DEFAULT '', start_d NVARCHAR(10) NOT NULL DEFAULT '', end_d NVARCHAR(10) NOT NULL DEFAULT '', salary NVARCHAR(200) NOT NULL DEFAULT '', body NVARCHAR(MAX) NOT NULL DEFAULT '', status NVARCHAR(20) NOT NULL DEFAULT 'active', created NVARCHAR(19) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('holidays') IS NULL CREATE TABLE holidays(id INT IDENTITY PRIMARY KEY, day NVARCHAR(10) NOT NULL UNIQUE, name NVARCHAR(120) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('patterns') IS NULL CREATE TABLE patterns(id INT IDENTITY PRIMARY KEY, name NVARCHAR(120) NOT NULL, cycle NVARCHAR(300) NOT NULL)""",
    # 100.22.0: الجدول الذكي — وردية يوم محدد لموظف (تتقدّم على الوردية الثابتة/التناوب). shift_id=0 راحة
    """IF OBJECT_ID('roster') IS NULL CREATE TABLE roster(emp_id INT NOT NULL, day NVARCHAR(10) NOT NULL, shift_id INT NOT NULL DEFAULT 0, PRIMARY KEY(emp_id, day))""",
    """IF OBJECT_ID('leaves') IS NULL CREATE TABLE leaves(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
        kind NVARCHAR(20) NOT NULL, start_d NVARCHAR(10) NOT NULL, end_d NVARCHAR(10) NOT NULL, days INT NOT NULL DEFAULT 1,
        status NVARCHAR(10) NOT NULL DEFAULT 'pending', note NVARCHAR(400) NOT NULL DEFAULT '', created NVARCHAR(20) NOT NULL DEFAULT '', decided_by NVARCHAR(60) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('loans') IS NULL CREATE TABLE loans(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
        amount NVARCHAR(200) NOT NULL, installment NVARCHAR(200) NOT NULL, start_month NVARCHAR(7) NOT NULL, note NVARCHAR(400) NOT NULL DEFAULT '', stopped BIT NOT NULL DEFAULT 0)""",
    """IF OBJECT_ID('adjustments') IS NULL CREATE TABLE adjustments(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL REFERENCES employees(id) ON DELETE CASCADE,
        month NVARCHAR(7) NOT NULL, kind NVARCHAR(12) NOT NULL, hours FLOAT NOT NULL DEFAULT 0, amount NVARCHAR(200) NOT NULL, note NVARCHAR(400) NOT NULL DEFAULT '', created NVARCHAR(20) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('hr_warnings') IS NULL CREATE TABLE hr_warnings(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL, day NVARCHAR(10) NOT NULL,
        title NVARCHAR(200) NOT NULL, detail NVARCHAR(500) NOT NULL DEFAULT '', state NVARCHAR(60) NOT NULL DEFAULT '', created NVARCHAR(20) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('hr_custody') IS NULL CREATE TABLE hr_custody(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL, day NVARCHAR(10) NOT NULL,
        title NVARCHAR(200) NOT NULL, detail NVARCHAR(500) NOT NULL DEFAULT '', state NVARCHAR(60) NOT NULL DEFAULT '', created NVARCHAR(20) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('hr_reviews') IS NULL CREATE TABLE hr_reviews(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL, day NVARCHAR(10) NOT NULL,
        title NVARCHAR(200) NOT NULL, detail NVARCHAR(500) NOT NULL DEFAULT '', state NVARCHAR(60) NOT NULL DEFAULT '', created NVARCHAR(20) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('hr_files') IS NULL CREATE TABLE hr_files(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL, name NVARCHAR(200) NOT NULL,
        size INT NOT NULL DEFAULT 0, data NVARCHAR(MAX) NOT NULL, created NVARCHAR(20) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('hr_loan_requests') IS NULL CREATE TABLE hr_loan_requests(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL, amount NVARCHAR(200) NOT NULL,
        months INT NOT NULL DEFAULT 1, note NVARCHAR(200) NOT NULL DEFAULT '', status NVARCHAR(20) NOT NULL DEFAULT 'pending', created NVARCHAR(20) NOT NULL DEFAULT '', decided_by NVARCHAR(60) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('errands') IS NULL CREATE TABLE errands(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL, day NVARCHAR(10) NOT NULL, kind NVARCHAR(10) NOT NULL,
        place NVARCHAR(100) NOT NULL, expected NVARCHAR(5) NOT NULL, note NVARCHAR(200) NOT NULL DEFAULT '', status NVARCHAR(10) NOT NULL DEFAULT 'pending',
        out_ts NVARCHAR(19) NOT NULL DEFAULT '', back_ts NVARCHAR(19) NOT NULL DEFAULT '', created NVARCHAR(20) NOT NULL DEFAULT '', decided_by NVARCHAR(60) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('audit') IS NULL CREATE TABLE audit(id INT IDENTITY PRIMARY KEY, ts NVARCHAR(19) NOT NULL, usr NVARCHAR(60) NOT NULL DEFAULT '', what NVARCHAR(500) NOT NULL DEFAULT '')""",
    # 100.33.0: كشف حساب الموظف (مدين/دائن) · سجل الزيادات والترقيات · إقفال رواتب الشهر
    """IF OBJECT_ID('emp_ledger') IS NULL CREATE TABLE emp_ledger(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL, day NVARCHAR(10) NOT NULL,
        memo NVARCHAR(200) NOT NULL DEFAULT '', ref NVARCHAR(40) NOT NULL DEFAULT '', debit NVARCHAR(200) NOT NULL DEFAULT '', credit NVARCHAR(200) NOT NULL DEFAULT '',
        created NVARCHAR(20) NOT NULL DEFAULT '', by_user NVARCHAR(60) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('salary_changes') IS NULL CREATE TABLE salary_changes(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL, day NVARCHAR(10) NOT NULL,
        old_val NVARCHAR(200) NOT NULL DEFAULT '', new_val NVARCHAR(200) NOT NULL DEFAULT '', kind NVARCHAR(20) NOT NULL DEFAULT 'raise', reason NVARCHAR(200) NOT NULL DEFAULT '',
        applied INT NOT NULL DEFAULT 0, created NVARCHAR(20) NOT NULL DEFAULT '', by_user NVARCHAR(60) NOT NULL DEFAULT '')""",
    # 100.37.3: سجل التعديلات بالقيمة القبلية والجديدة (مشفّرتين) — بيانات الموظف والإجازات والبصمات اليدوية
    """IF OBJECT_ID('change_log') IS NULL CREATE TABLE change_log(id INT IDENTITY PRIMARY KEY, ts NVARCHAR(20) NOT NULL DEFAULT '', usr NVARCHAR(60) NOT NULL DEFAULT '',
        entity NVARCHAR(20) NOT NULL DEFAULT '', ref_id INT NOT NULL DEFAULT 0, emp_id INT NOT NULL DEFAULT 0, field NVARCHAR(60) NOT NULL DEFAULT '',
        old_val NVARCHAR(MAX) NOT NULL DEFAULT '', new_val NVARCHAR(MAX) NOT NULL DEFAULT '')""",
    # 101.1.0: طلبات «بموافقة المدير» (انظر approvals)
    """IF OBJECT_ID('approval_requests') IS NULL CREATE TABLE approval_requests(id INT IDENTITY PRIMARY KEY, created NVARCHAR(20) NOT NULL DEFAULT '',
        usr NVARCHAR(60) NOT NULL DEFAULT '', usr_name NVARCHAR(100) NOT NULL DEFAULT '', op NVARCHAR(30) NOT NULL DEFAULT '', emp_id INT NOT NULL DEFAULT 0,
        title NVARCHAR(200) NOT NULL DEFAULT '', old_txt NVARCHAR(400) NOT NULL DEFAULT '', new_txt NVARCHAR(400) NOT NULL DEFAULT '',
        reason NVARCHAR(400) NOT NULL DEFAULT '', payload NVARCHAR(MAX) NOT NULL DEFAULT '', status NVARCHAR(12) NOT NULL DEFAULT 'pending',
        decided_by NVARCHAR(60) NOT NULL DEFAULT '', decided NVARCHAR(20) NOT NULL DEFAULT '', reject_reason NVARCHAR(400) NOT NULL DEFAULT '', seen INT NOT NULL DEFAULT 0)""",
    # 100.38.0: طلبات واعتماد الإضافي (انظر otreq)
    """IF OBJECT_ID('ot_requests') IS NULL CREATE TABLE ot_requests(id INT IDENTITY PRIMARY KEY, emp_id INT NOT NULL, day NVARCHAR(10) NOT NULL,
        hours FLOAT NOT NULL DEFAULT 0, note NVARCHAR(200) NOT NULL DEFAULT '', status NVARCHAR(12) NOT NULL DEFAULT 'pending', src NVARCHAR(12) NOT NULL DEFAULT '',
        created NVARCHAR(20) NOT NULL DEFAULT '', decided_by NVARCHAR(60) NOT NULL DEFAULT '', decided NVARCHAR(20) NOT NULL DEFAULT '')""",
    """IF OBJECT_ID('payroll_close') IS NULL CREATE TABLE payroll_close(month NVARCHAR(7) NOT NULL PRIMARY KEY, status NVARCHAR(12) NOT NULL DEFAULT 'open',
        log NVARCHAR(MAX) NOT NULL DEFAULT '', snap NVARCHAR(MAX) NOT NULL DEFAULT '')""",
    # 100.42.0: كاميرات الأقسام (IP) — كلمة السر مشفّرة بمفتاح القاعدة (pass_enc)، بلا أي تسجيل
    """IF OBJECT_ID('cameras') IS NULL CREATE TABLE cameras(id INT IDENTITY PRIMARY KEY, name NVARCHAR(120) NOT NULL, dept_id INT NULL,
        brand NVARCHAR(20) NOT NULL DEFAULT 'hikvision', path NVARCHAR(20) NOT NULL DEFAULT '', ip NVARCHAR(60) NOT NULL, rtsp_port INT NOT NULL DEFAULT 554,
        http_port INT NOT NULL DEFAULT 80, username NVARCHAR(120) NOT NULL DEFAULT '', pass_enc NVARCHAR(600) NOT NULL DEFAULT '', channel INT NOT NULL DEFAULT 1,
        quality NVARCHAR(8) NOT NULL DEFAULT 'sub', enabled INT NOT NULL DEFAULT 1, rtsp_tpl NVARCHAR(500) NOT NULL DEFAULT '', snap_path NVARCHAR(300) NOT NULL DEFAULT '',
        model NVARCHAR(120) NOT NULL DEFAULT '', created NVARCHAR(20) NOT NULL DEFAULT '')""",
]

SQLITE = [
    "CREATE TABLE IF NOT EXISTS meta(k TEXT PRIMARY KEY, v TEXT NOT NULL)",
    """CREATE TABLE IF NOT EXISTS users(id INTEGER PRIMARY KEY AUTOINCREMENT, username TEXT NOT NULL UNIQUE, full_name TEXT NOT NULL DEFAULT '',
        pass_hash TEXT NOT NULL, role TEXT NOT NULL DEFAULT 'viewer', perms TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1,
        created TEXT NOT NULL DEFAULT '', last_login TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS departments(id INTEGER PRIMARY KEY AUTOINCREMENT, name_ar TEXT NOT NULL UNIQUE, name_en TEXT NOT NULL DEFAULT '', manager TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS shifts(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, start_t TEXT NOT NULL DEFAULT '08:00', end_t TEXT NOT NULL DEFAULT '16:00',
        grace_min INTEGER NOT NULL DEFAULT 10, break_min INTEGER NOT NULL DEFAULT 0, ot_mult REAL NOT NULL DEFAULT 1.5, weekend TEXT NOT NULL DEFAULT '4,5', active INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS employees(id INTEGER PRIMARY KEY AUTOINCREMENT, code TEXT NOT NULL UNIQUE, name_ar TEXT NOT NULL DEFAULT '', name_en TEXT NOT NULL DEFAULT '',
        dept_id INTEGER REFERENCES departments(id) ON DELETE SET NULL, job_title TEXT NOT NULL DEFAULT '', shift_id INTEGER REFERENCES shifts(id) ON DELETE SET NULL,
        hire_date TEXT NOT NULL DEFAULT '', salary_type TEXT NOT NULL DEFAULT 'hourly', phone TEXT NOT NULL DEFAULT '', national_id TEXT NOT NULL DEFAULT '',
        email TEXT NOT NULL DEFAULT '', hourly_rate TEXT NOT NULL DEFAULT '', base_salary TEXT NOT NULL DEFAULT '', allowances TEXT NOT NULL DEFAULT '',
        auth_methods TEXT NOT NULL DEFAULT 'finger,palm,password,card,face', card_no TEXT NOT NULL DEFAULT '', device_uid INTEGER NOT NULL DEFAULT 0,
        notes TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS devices(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, ip TEXT NOT NULL, port INTEGER NOT NULL DEFAULT 4370,
        password INTEGER NOT NULL DEFAULT 0, serial TEXT NOT NULL DEFAULT '', last_sync TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1)""",
    """CREATE TABLE IF NOT EXISTS punches(id INTEGER PRIMARY KEY AUTOINCREMENT, device_id INTEGER NOT NULL DEFAULT 0, code TEXT NOT NULL, ts TEXT NOT NULL,
        status INTEGER NOT NULL DEFAULT 0, punch INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT 'sync')""",
    "CREATE UNIQUE INDEX IF NOT EXISTS ux_punch ON punches(device_id, code, ts)",
    "CREATE INDEX IF NOT EXISTS ix_punch_ts ON punches(ts)",
    "CREATE INDEX IF NOT EXISTS ix_punch_code_ts ON punches(code, ts)",
    """CREATE TABLE IF NOT EXISTS contracts(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL, no TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT '', start_d TEXT NOT NULL DEFAULT '', end_d TEXT NOT NULL DEFAULT '', salary TEXT NOT NULL DEFAULT '', body TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'active', created TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS holidays(id INTEGER PRIMARY KEY AUTOINCREMENT, day TEXT NOT NULL UNIQUE, name TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS patterns(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, cycle TEXT NOT NULL)""",
    """CREATE TABLE IF NOT EXISTS roster(emp_id INTEGER NOT NULL, day TEXT NOT NULL, shift_id INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(emp_id, day))""",
    """CREATE TABLE IF NOT EXISTS leaves(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, kind TEXT NOT NULL,
        start_d TEXT NOT NULL, end_d TEXT NOT NULL, days INTEGER NOT NULL DEFAULT 1, status TEXT NOT NULL DEFAULT 'pending', note TEXT NOT NULL DEFAULT '',
        created TEXT NOT NULL DEFAULT '', decided_by TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS loans(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, amount TEXT NOT NULL,
        installment TEXT NOT NULL, start_month TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', stopped INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS adjustments(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL REFERENCES employees(id) ON DELETE CASCADE, month TEXT NOT NULL,
        kind TEXT NOT NULL, hours REAL NOT NULL DEFAULT 0, amount TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', created TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS hr_warnings(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL, day TEXT NOT NULL, title TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '', state TEXT NOT NULL DEFAULT '', created TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS hr_custody(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL, day TEXT NOT NULL, title TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '', state TEXT NOT NULL DEFAULT '', created TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS hr_reviews(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL, day TEXT NOT NULL, title TEXT NOT NULL,
        detail TEXT NOT NULL DEFAULT '', state TEXT NOT NULL DEFAULT '', created TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS hr_files(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL, name TEXT NOT NULL,
        size INTEGER NOT NULL DEFAULT 0, data TEXT NOT NULL, created TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS hr_loan_requests(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL, amount TEXT NOT NULL, months INTEGER NOT NULL DEFAULT 1,
        note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending', created TEXT NOT NULL DEFAULT '', decided_by TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS errands(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL, day TEXT NOT NULL, kind TEXT NOT NULL, place TEXT NOT NULL,
        expected TEXT NOT NULL, note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending', out_ts TEXT NOT NULL DEFAULT '', back_ts TEXT NOT NULL DEFAULT '',
        created TEXT NOT NULL DEFAULT '', decided_by TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS audit(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL, usr TEXT NOT NULL DEFAULT '', what TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS emp_ledger(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL, day TEXT NOT NULL, memo TEXT NOT NULL DEFAULT '',
        ref TEXT NOT NULL DEFAULT '', debit TEXT NOT NULL DEFAULT '', credit TEXT NOT NULL DEFAULT '', created TEXT NOT NULL DEFAULT '', by_user TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS salary_changes(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL, day TEXT NOT NULL, old_val TEXT NOT NULL DEFAULT '',
        new_val TEXT NOT NULL DEFAULT '', kind TEXT NOT NULL DEFAULT 'raise', reason TEXT NOT NULL DEFAULT '', applied INTEGER NOT NULL DEFAULT 0,
        created TEXT NOT NULL DEFAULT '', by_user TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS change_log(id INTEGER PRIMARY KEY AUTOINCREMENT, ts TEXT NOT NULL DEFAULT '', usr TEXT NOT NULL DEFAULT '',
        entity TEXT NOT NULL DEFAULT '', ref_id INTEGER NOT NULL DEFAULT 0, emp_id INTEGER NOT NULL DEFAULT 0, field TEXT NOT NULL DEFAULT '',
        old_val TEXT NOT NULL DEFAULT '', new_val TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS approval_requests(id INTEGER PRIMARY KEY AUTOINCREMENT, created TEXT NOT NULL DEFAULT '', usr TEXT NOT NULL DEFAULT '',
        usr_name TEXT NOT NULL DEFAULT '', op TEXT NOT NULL DEFAULT '', emp_id INTEGER NOT NULL DEFAULT 0, title TEXT NOT NULL DEFAULT '',
        old_txt TEXT NOT NULL DEFAULT '', new_txt TEXT NOT NULL DEFAULT '', reason TEXT NOT NULL DEFAULT '', payload TEXT NOT NULL DEFAULT '',
        status TEXT NOT NULL DEFAULT 'pending', decided_by TEXT NOT NULL DEFAULT '', decided TEXT NOT NULL DEFAULT '', reject_reason TEXT NOT NULL DEFAULT '',
        seen INTEGER NOT NULL DEFAULT 0)""",
    """CREATE TABLE IF NOT EXISTS ot_requests(id INTEGER PRIMARY KEY AUTOINCREMENT, emp_id INTEGER NOT NULL, day TEXT NOT NULL, hours REAL NOT NULL DEFAULT 0,
        note TEXT NOT NULL DEFAULT '', status TEXT NOT NULL DEFAULT 'pending', src TEXT NOT NULL DEFAULT '', created TEXT NOT NULL DEFAULT '',
        decided_by TEXT NOT NULL DEFAULT '', decided TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS payroll_close(month TEXT NOT NULL PRIMARY KEY, status TEXT NOT NULL DEFAULT 'open', log TEXT NOT NULL DEFAULT '', snap TEXT NOT NULL DEFAULT '')""",
    """CREATE TABLE IF NOT EXISTS cameras(id INTEGER PRIMARY KEY AUTOINCREMENT, name TEXT NOT NULL, dept_id INTEGER NULL, brand TEXT NOT NULL DEFAULT 'hikvision',
        path TEXT NOT NULL DEFAULT '', ip TEXT NOT NULL, rtsp_port INTEGER NOT NULL DEFAULT 554, http_port INTEGER NOT NULL DEFAULT 80, username TEXT NOT NULL DEFAULT '',
        pass_enc TEXT NOT NULL DEFAULT '', channel INTEGER NOT NULL DEFAULT 1, quality TEXT NOT NULL DEFAULT 'sub', enabled INTEGER NOT NULL DEFAULT 1,
        rtsp_tpl TEXT NOT NULL DEFAULT '', snap_path TEXT NOT NULL DEFAULT '', model TEXT NOT NULL DEFAULT '', created TEXT NOT NULL DEFAULT '')""",
]

VERSION = 5

# أعمدة جديدة على جدول الموظفين (ترقية قواعد البيانات القديمة بلا فقدان بيانات)
EMP_NEW = [("ot_rate", "NVARCHAR(200) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"), ("pattern_id", "INT NULL", "INTEGER NULL"),
           ("pattern_start", "NVARCHAR(10) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''")]

# بيانات شخصية/عائلية/وظيفية موسّعة (طلب المستخدم المباشر حسب تصميم البرنامج المرجعي القديم "الذاتية"):
# الحالة الاجتماعية، التعليم، العنوان التفصيلي، جهة اتصال الطوارئ، وبيانات وظيفية إضافية.
EMP_NEW2 = [("marital_status", "NVARCHAR(20) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("kids_count", "INT NOT NULL DEFAULT 0", "INTEGER NOT NULL DEFAULT 0"),
            ("dependents_count", "INT NOT NULL DEFAULT 0", "INTEGER NOT NULL DEFAULT 0"),
            ("wives_count", "INT NOT NULL DEFAULT 0", "INTEGER NOT NULL DEFAULT 0"),
            ("education", "NVARCHAR(120) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("major", "NVARCHAR(120) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("religion", "NVARCHAR(60) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("birth_place", "NVARCHAR(120) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("nationality", "NVARCHAR(60) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("passport_no", "NVARCHAR(60) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("governorate", "NVARCHAR(80) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("region", "NVARCHAR(120) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("address", "NVARCHAR(300) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("emergency_name", "NVARCHAR(120) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("emergency_relation", "NVARCHAR(60) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("emergency_phone", "NVARCHAR(60) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("job_category", "NVARCHAR(80) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("last_promotion", "NVARCHAR(10) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("prev_job", "NVARCHAR(120) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("prev_employer", "NVARCHAR(120) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("appoint_type", "NVARCHAR(20) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''")]

# تواريخ انتهاء (إقامة/جواز/عقد) — لتنبيهات صفحة "متابعة الموظفين" (نص YYYY-MM-DD زي باقي حقول التاريخ
# بالبرنامج، بلا تشفير زي باقي الحقول الشخصية).
EMP_NEW3 = [("iqama_exp", "NVARCHAR(10) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("passport_exp", "NVARCHAR(10) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("contract_end", "NVARCHAR(10) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''")]

# لون مميّز لكل قسم (طلب المستخدم: "بدي يجيب لي نظام الأقسام ملونين، كل قسم له لون محدد") — نص Hex
# (مثل #9a6a3c) يُستعمل كشارة لونية بقوائم الموظفين والتقارير بدل اللون الموحّد القديم.
DEPT_NEW = [("color", "NVARCHAR(9) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''")]

# رمز شخصي (PIN من 4-8 أرقام، مشفَّر بنفس تجزئة كلمات سر المستخدمين) لتسجيل الدخول/الخروج عبر صفحة
# الجوال (checkin) — يربط جوال الموظف بسجله أول مرة، بدل أي كلمة سر أخرى.
EMP_NEW4 = [("pin_hash", "NVARCHAR(200) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''")]

# بيانات البنك (مشفّرة كالهاتف/الهوية) + صورة شخصية وصورة هوية (Base64، غير مشفّرتين — نفس معاملة الصور
# بباقي البرنامج) — طلب المستخدم المباشر: "بدنا نضيف موضوع البنك... وصورة شخصية لكل موظف... وسحب صورة الهوية".
EMP_NEW5 = [("bank_name", "NVARCHAR(200) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("bank_account", "NVARCHAR(400) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("bank_iban", "NVARCHAR(400) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("bank_address", "NVARCHAR(300) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("photo_b64", "NVARCHAR(MAX) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("id_photo_b64", "NVARCHAR(MAX) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''")]

# دوام وبيانات عمل إضافية: أيام راحة خاصة بالموظف حسب طبيعة عمله + بيانات مقترحة (طلب المستخدم)
EMP_NEW7 = [("rest_days", "NVARCHAR(20) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("gender", "NVARCHAR(10) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("blood_type", "NVARCHAR(10) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("work_location", "NVARCHAR(120) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("probation_end", "NVARCHAR(10) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("insurance_no", "NVARCHAR(60) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            ("work_nature", "NVARCHAR(20) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''")]

EMP_NEW9 = [("work_start", "NVARCHAR(5) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),      # وقت دوام خاص بالموظف (فارغ = حسب الوردية)
            ("work_end", "NVARCHAR(5) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
            # 100.32.0: دوام خاص لكل يوم «يوم=HH:MM-HH:MM;…» (رقم اليوم: 0 الاثنين … 6 الأحد؛ اليوم الغائب = راحة)
            ("day_hours", "NVARCHAR(200) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''")]
EMP_NEW8 = [
    ('nickname', "NVARCHAR(60) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('mother_name', "NVARCHAR(60) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('phone2', "NVARCHAR(60) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('whatsapp', "NVARCHAR(60) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('notify_wa', 'INT NOT NULL DEFAULT 1', 'INTEGER NOT NULL DEFAULT 1'),
    ('notify_mail', 'INT NOT NULL DEFAULT 1', 'INTEGER NOT NULL DEFAULT 1'),
    ('daily_hours', 'FLOAT NOT NULL DEFAULT 8', 'REAL NOT NULL DEFAULT 8'),
    ('break_min', 'INT NOT NULL DEFAULT 0', 'INTEGER NOT NULL DEFAULT 0'),
    ('late_grace', 'INT NOT NULL DEFAULT 10', 'INTEGER NOT NULL DEFAULT 10'),
    ('early_grace', 'INT NOT NULL DEFAULT 5', 'INTEGER NOT NULL DEFAULT 5'),
    ('absent_limit', 'INT NOT NULL DEFAULT 3', 'INTEGER NOT NULL DEFAULT 3'),
    ('late_deduct', 'INT NOT NULL DEFAULT 1', 'INTEGER NOT NULL DEFAULT 1'),
    ('count_break', 'INT NOT NULL DEFAULT 0', 'INTEGER NOT NULL DEFAULT 0'),
    ('need_in', 'INT NOT NULL DEFAULT 1', 'INTEGER NOT NULL DEFAULT 1'),
    ('need_out', 'INT NOT NULL DEFAULT 1', 'INTEGER NOT NULL DEFAULT 1'),
    ('mobile_ok', 'INT NOT NULL DEFAULT 1', 'INTEGER NOT NULL DEFAULT 1'),
    ('need_gps', 'INT NOT NULL DEFAULT 0', 'INTEGER NOT NULL DEFAULT 0'),
    ('leave_annual', 'FLOAT NOT NULL DEFAULT 21', 'REAL NOT NULL DEFAULT 21'),
    ('leave_sick', 'FLOAT NOT NULL DEFAULT 14', 'REAL NOT NULL DEFAULT 14'),
    ('leave_emerg', 'FLOAT NOT NULL DEFAULT 3', 'REAL NOT NULL DEFAULT 3'),
    ('leave_carry', 'FLOAT NOT NULL DEFAULT 0', 'REAL NOT NULL DEFAULT 0'),
    ('carry_over', 'INT NOT NULL DEFAULT 1', 'INTEGER NOT NULL DEFAULT 1'),
    ('alt_shifts', "NVARCHAR(200) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('grade', "NVARCHAR(80) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('manager_name', "NVARCHAR(80) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('cost_center', "NVARCHAR(80) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('confirm_date', "NVARCHAR(80) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('next_review', "NVARCHAR(80) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('permit_no', "NVARCHAR(80) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('permit_exp', "NVARCHAR(80) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('license_info', "NVARCHAR(80) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('skills', "NVARCHAR(300) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('languages', "NVARCHAR(200) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('career_log', "NVARCHAR(1500) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('custody_note', "NVARCHAR(300) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('pay_cycle', "NVARCHAR(20) NOT NULL DEFAULT 'monthly'", "TEXT NOT NULL DEFAULT 'monthly'"),
    ('pay_day', 'INT NOT NULL DEFAULT 28', 'INTEGER NOT NULL DEFAULT 28'),
    ('pay_method', "NVARCHAR(20) NOT NULL DEFAULT 'bank'", "TEXT NOT NULL DEFAULT 'bank'"),
    ('salary_from', "NVARCHAR(10) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('month_days', 'INT NOT NULL DEFAULT 26', 'INTEGER NOT NULL DEFAULT 26'),
    ('allow_json', "NVARCHAR(600) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('deduct_json', "NVARCHAR(400) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('ot_weekday', 'FLOAT NOT NULL DEFAULT 1.5', 'REAL NOT NULL DEFAULT 1.5'),
    ('ot_holiday', 'FLOAT NOT NULL DEFAULT 2', 'REAL NOT NULL DEFAULT 2'),
    ('ot_cap', 'INT NOT NULL DEFAULT 0', 'INTEGER NOT NULL DEFAULT 0'),
    ('ot_min', 'INT NOT NULL DEFAULT 0', 'INTEGER NOT NULL DEFAULT 0'),
    ('commission_pct', 'FLOAT NOT NULL DEFAULT 0', 'REAL NOT NULL DEFAULT 0'),
    ('attend_bonus', 'FLOAT NOT NULL DEFAULT 0', 'REAL NOT NULL DEFAULT 0'),
    ('annual_bonus', "NVARCHAR(40) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('bank_accounts', "NVARCHAR(3000) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('wallet_provider', "NVARCHAR(40) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('wallet_no', "NVARCHAR(200) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('bank_split', "NVARCHAR(20) NOT NULL DEFAULT 'pct'", "TEXT NOT NULL DEFAULT 'pct'"),
    ('fp_color', "NVARCHAR(9) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('fp_auto', 'INT NOT NULL DEFAULT 1', 'INTEGER NOT NULL DEFAULT 1'),
    ('device_priv', 'INT NOT NULL DEFAULT 0', 'INTEGER NOT NULL DEFAULT 0'),
    ('fp_fingers', "NVARCHAR(30) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''")]

# 100.37.3: تاريخ انتهاء الفحص الطبي / الشهادة الصحية — ضمن تنبيهات الوثائق
EMP_NEW10 = [("medical_exp", "NVARCHAR(10) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''")]

EMP_NEW6 = [("birth_date", "NVARCHAR(10) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''")]

# أعمدة جديدة على جدول الأجهزة: دعم ماركة الجهاز (ZKTeco الافتراضي أو Hikvision عبر ISAPI) وبيانات اعتماد HTTP
DEV_NEW = [("brand", "NVARCHAR(20) NOT NULL DEFAULT 'zkteco'", "TEXT NOT NULL DEFAULT 'zkteco'"),
           ("http_user", "NVARCHAR(120) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
           ("http_pass", "NVARCHAR(200) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
           # الغرض من الجهاز: 'attendance' (حضور وانصراف، الافتراضي) أو 'door' (فتح أبواب فقط — بصماته
           # لا تُحتسب حضوراً، تُسجَّل في سجل التدقيق فقط حتى لا تُفسَد حسابات الحضور/الرواتب بالخطأ)
           ("punch_mode", "NVARCHAR(20) NOT NULL DEFAULT 'attendance'", "TEXT NOT NULL DEFAULT 'attendance'"),
           # لغة سحب اسم المستخدم من الجهاز (طلب المستخدم المباشر: خيار صريح بدل الاعتماد فقط على الكشف
           # التلقائي): 'auto' (افتراضي، يحتفظ بالسلوك الحالي)، أو 'ar'/'en' لإجبار سحب الاسم بلغة معيّنة.
           ("name_lang", "NVARCHAR(10) NOT NULL DEFAULT 'auto'", "TEXT NOT NULL DEFAULT 'auto'"),
           # فترة سحب خاصة بهذا الجهاز بالدقائق (100.10.1): 0 = يتبع الفترة العامة في «التقارير الآلية»
           ("sync_min", "INT NOT NULL DEFAULT 0", "INTEGER NOT NULL DEFAULT 0")]


USER_NEW = [
    ('perms_x', "NVARCHAR(MAX) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),          # صلاحيات إضافية/مسحوبة (10.4)
    ('dept_scope', "NVARCHAR(200) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),        # أقسام مسموحة (فارغ = الكل)
    ('max_amount', "FLOAT NOT NULL DEFAULT 0", "REAL NOT NULL DEFAULT 0"),                  # أقصى مبلغ سلفة/تسوية بدون اعتماد (0 = بلا حد)
    ('login_hours', "NVARCHAR(20) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),        # ساعات الدخول «08:00-18:00» (فارغ = دائماً)
    ('fail_count', "INT NOT NULL DEFAULT 0", "INTEGER NOT NULL DEFAULT 0"),
    ('locked_until', "NVARCHAR(20) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    # 100.41.0: درجة كل حقل حسّاس (مخفي/مقنّع/عرض/تعديل) — JSON بالفروقات عن الافتراضي (فارغ = نفس السلوك القديم)
    ('field_perms', "NVARCHAR(MAX) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
]


# 100.35.3: شهر إيقاف السلفة — الأقساط المخصومة قبل الإيقاف بتضل بالرواتب وكشف الحساب
LOAN_NEW = [
    ('stopped_month', "NVARCHAR(7) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
]


# 100.41.0: سجل التعديلات الكامل — من أي جهاز، السبب، التراجع (undo_of)، بيانات التراجع (meta مشفّرة)، وسلسلة توقيع
CHG_NEW = [
    ('pc', "NVARCHAR(80) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('reason', "NVARCHAR(300) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('undo_of', "INT NOT NULL DEFAULT 0", "INTEGER NOT NULL DEFAULT 0"),
    ('meta', "NVARCHAR(MAX) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('prev', "NVARCHAR(64) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('mac', "NVARCHAR(64) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
]


# 100.30.1 (R4): سلسلة مفتاحية لسجل التدقيق (auditchain.py) — أعمدة إضافية فقط، الأسطر القديمة تبقى كما هي
AUDIT_NEW = [
    ('prev', "NVARCHAR(64) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
    ('mac', "NVARCHAR(64) NOT NULL DEFAULT ''", "TEXT NOT NULL DEFAULT ''"),
]


def _upgrade(db, table, new_cols):
    if db.kind == "mssql":
        for col, m, _ in new_cols:
            db.x("IF COL_LENGTH('%s','%s') IS NULL ALTER TABLE %s ADD %s %s" % (table, col, table, col, m))
    else:
        have = {r["name"] for r in db.q("PRAGMA table_info(%s)" % table)}
        for col, _, l in new_cols:
            if col not in have:
                db.x("ALTER TABLE %s ADD COLUMN %s %s" % (table, col, l))


def stamp():
    """100.17.8: بصمة شكل القاعدة (الجداول + الأعمدة + الفهارس). تتغيّر تلقائياً مع أي تعديل على الشكل."""
    import hashlib
    from . import netsys, health
    parts = (VERSION, MSSQL, SQLITE, EMP_NEW, EMP_NEW2, EMP_NEW3, EMP_NEW4, EMP_NEW5, EMP_NEW6, EMP_NEW7, EMP_NEW8, EMP_NEW9, EMP_NEW10,
             USER_NEW, DEPT_NEW, DEV_NEW, AUDIT_NEW, LOAN_NEW, CHG_NEW, netsys.NET_MSSQL, netsys.UPD_MSSQL, health.INDEXES)
    return hashlib.sha1(repr(parts).encode("utf-8"), usedforsecurity=False).hexdigest()[:16]


def up_to_date(db):
    """100.17.8: تشغيل سريع على الشبكة — لو القاعدة مجهّزة مسبقاً بنفس الشكل يكفي استعلام واحد بدل ~120 أمر
    (فحص جداول/أعمدة/فهارس) في كل تشغيل لكل جهاز. أول جهاز يُحدَّث يجهّزها مرة واحدة وكل الباقي يدخل فوراً."""
    try:
        r = db.one("SELECT v FROM meta WHERE k=?", ("schema_stamp",))
        return bool(r) and str(r["v"]) == stamp()
    except Exception:
        return False


def create(db, force=False):
    """100.40.0: بمهلة SQL Server العادية حتى لو من خيط الواجهة (ترقية الجداول عند الفتح ممكن تاخد أكثر من 4 ثواني)."""
    from . import sqlsrv
    with sqlsrv.slow():
        return _create_slow(db, force)


def _create_slow(db, force=False):
    if not force and db.kind == "mssql" and up_to_date(db):
        return False
    _create(db)
    try:
        st = stamp()
        if not db.one("SELECT v FROM meta WHERE k=?", ("schema_stamp",)):
            db.insert("meta", {"k": "schema_stamp", "v": st})
        else:
            db.x("UPDATE meta SET v=? WHERE k=?", (st, "schema_stamp"))
    except Exception:
        pass
    return True


def _create(db):
    for stmt in (MSSQL if db.kind == "mssql" else SQLITE):
        db.x(stmt)
    _upgrade(db, "employees", EMP_NEW)
    _upgrade(db, "employees", EMP_NEW2)
    _upgrade(db, "employees", EMP_NEW3)
    _upgrade(db, "employees", EMP_NEW4)
    _upgrade(db, "employees", EMP_NEW5)
    _upgrade(db, "employees", EMP_NEW6)
    _upgrade(db, "employees", EMP_NEW7)
    _upgrade(db, "employees", EMP_NEW8)
    _upgrade(db, "employees", EMP_NEW9)
    _upgrade(db, "employees", EMP_NEW10)
    _upgrade(db, "users", USER_NEW)
    _upgrade(db, "departments", DEPT_NEW)
    _upgrade(db, "devices", DEV_NEW)
    _upgrade(db, "audit", AUDIT_NEW)
    _upgrade(db, "loans", LOAN_NEW)
    _upgrade(db, "change_log", CHG_NEW)
    from .netsys import ensure_table                        # أجهزة الشبكة المتصلة (10.12.0)
    ensure_table(db)
    try:                                                    # 100.12.0: فهارس السرعة للبيانات الضخمة (تُنشأ مرة واحدة)
        from .health import create_indexes
        create_indexes(db)
    except Exception:
        pass
    if not db.one("SELECT v FROM meta WHERE k=?", ("schema",)):
        db.insert("meta", {"k": "schema", "v": str(VERSION)})
    else:
        db.x("UPDATE meta SET v=? WHERE k=?", (str(VERSION), "schema"))
