-- ZK Attendance Pro  |  Osama Zidan - IT & Communication Technology
-- مخطط قاعدة البيانات الكامل (SQL). البرنامج ينشئ هذه القاعدة تلقائياً عند أول تشغيل
-- داخل الملف المشفّر: %APPDATA%\ZKAttendancePro3\attendance.zkdb  (AES-256-GCM بكود قاعدة البيانات).
-- هذا الملف للتوثيق والاطلاع فقط؛ لا يُستعمل لفتح القاعدة.
-- الجداول: meta, settings, users, departments, shifts, employees, devices, punches, holidays, leaves, advances, adjustments, payroll_runs, audit
-- العروض: v_emp

CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS settings(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS users(
  id INTEGER PRIMARY KEY, username TEXT UNIQUE NOT NULL, full_name TEXT NOT NULL DEFAULT '', pass_hash TEXT NOT NULL,
  role TEXT NOT NULL DEFAULT 'viewer', perms TEXT NOT NULL DEFAULT '', active INTEGER NOT NULL DEFAULT 1,
  created TEXT, last_login TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS departments(
  id INTEGER PRIMARY KEY, name_ar TEXT NOT NULL UNIQUE, name_en TEXT NOT NULL DEFAULT '', manager TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS shifts(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, name_en TEXT NOT NULL DEFAULT '',
  start TEXT NOT NULL DEFAULT '08:00', end TEXT NOT NULL DEFAULT '16:00',
  grace_min INTEGER NOT NULL DEFAULT 10, break_min INTEGER NOT NULL DEFAULT 0,
  ot_mult REAL NOT NULL DEFAULT 1.5, weekend TEXT NOT NULL DEFAULT '4,5', active INTEGER NOT NULL DEFAULT 1);
CREATE TABLE IF NOT EXISTS employees(
  id INTEGER PRIMARY KEY, code TEXT UNIQUE NOT NULL,
  name_ar TEXT NOT NULL DEFAULT '', name_en TEXT NOT NULL DEFAULT '',
  dept_id INTEGER REFERENCES departments(id) ON DELETE SET NULL,
  job_title TEXT NOT NULL DEFAULT '', phone TEXT NOT NULL DEFAULT '', email TEXT NOT NULL DEFAULT '',
  national_id TEXT NOT NULL DEFAULT '', hire_date TEXT NOT NULL DEFAULT '', notes TEXT NOT NULL DEFAULT '',
  shift_id INTEGER REFERENCES shifts(id) ON DELETE SET NULL,
  salary_type TEXT NOT NULL DEFAULT 'hourly', hourly_rate REAL NOT NULL DEFAULT 0,
  base_salary REAL NOT NULL DEFAULT 0, allowances REAL NOT NULL DEFAULT 0,
  auth_methods TEXT NOT NULL DEFAULT 'finger,palm,password,card,face',
  card_no TEXT NOT NULL DEFAULT '', device_privilege INTEGER NOT NULL DEFAULT 0, device_uid INTEGER NOT NULL DEFAULT 0,
  active INTEGER NOT NULL DEFAULT 1);
CREATE VIEW IF NOT EXISTS v_emp AS SELECT e.*,
  COALESCE(NULLIF(e.name_ar,''), NULLIF(e.name_en,''), e.code) AS name,
  COALESCE(d.name_ar,'') AS dept FROM employees e LEFT JOIN departments d ON d.id=e.dept_id;
CREATE TABLE IF NOT EXISTS devices(
  id INTEGER PRIMARY KEY, name TEXT NOT NULL, ip TEXT NOT NULL, port INTEGER NOT NULL DEFAULT 4370,
  password INTEGER NOT NULL DEFAULT 0, serial TEXT NOT NULL DEFAULT '', enabled INTEGER NOT NULL DEFAULT 1,
  live INTEGER NOT NULL DEFAULT 1, last_sync TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS punches(
  id INTEGER PRIMARY KEY, device_id INTEGER, code TEXT NOT NULL, ts TEXT NOT NULL,
  method INTEGER NOT NULL DEFAULT 0, state INTEGER NOT NULL DEFAULT 0, source TEXT NOT NULL DEFAULT 'sync',
  UNIQUE(device_id, code, ts));
CREATE INDEX IF NOT EXISTS ix_punch_code_ts ON punches(code, ts);
CREATE INDEX IF NOT EXISTS ix_punch_ts ON punches(ts);
CREATE TABLE IF NOT EXISTS holidays(day TEXT PRIMARY KEY, name TEXT NOT NULL DEFAULT '');
CREATE TABLE IF NOT EXISTS leaves(
  id INTEGER PRIMARY KEY, code TEXT NOT NULL, kind TEXT NOT NULL DEFAULT 'annual', start TEXT NOT NULL, end TEXT NOT NULL,
  status TEXT NOT NULL DEFAULT 'approved', note TEXT NOT NULL DEFAULT '', by TEXT NOT NULL DEFAULT '', created TEXT);
CREATE INDEX IF NOT EXISTS ix_leave_code ON leaves(code, start);
CREATE TABLE IF NOT EXISTS advances(
  id INTEGER PRIMARY KEY, code TEXT NOT NULL, amount REAL NOT NULL, start_month TEXT NOT NULL,
  months INTEGER NOT NULL DEFAULT 1, note TEXT NOT NULL DEFAULT '', by TEXT NOT NULL DEFAULT '', created TEXT);
CREATE TABLE IF NOT EXISTS adjustments(
  code TEXT NOT NULL, month TEXT NOT NULL, bonus REAL NOT NULL DEFAULT 0, deduction REAL NOT NULL DEFAULT 0,
  note TEXT NOT NULL DEFAULT '', PRIMARY KEY(code, month));
CREATE TABLE IF NOT EXISTS payroll_runs(
  month TEXT PRIMARY KEY, status TEXT NOT NULL DEFAULT 'approved', approved_by TEXT, approved_at TEXT,
  paid_at TEXT NOT NULL DEFAULT '', total REAL NOT NULL DEFAULT 0, snapshot TEXT NOT NULL DEFAULT '[]');
CREATE TABLE IF NOT EXISTS audit(
  id INTEGER PRIMARY KEY, ts TEXT NOT NULL, user TEXT, action TEXT, detail TEXT, prev TEXT, hash TEXT);
