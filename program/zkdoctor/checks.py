"""ZK Doctor: فحص وإصلاح بيئة ZK Attendance Pro (منطق بلا واجهة، قابل للاختبار).
كل فحص يرجع Check؛ والإصلاح لا يحذف شيئاً أبداً (يُعيد التسمية/ينقل إلى مجلد quarantine) فيمكن التراجع عنه."""
import json, os, platform, re, shutil, socket, subprocess, sys, time, zipfile
from datetime import datetime

OK, WARN, FAIL = "ok", "warn", "fail"
MAGIC = b"ZKBK2"
MIN_FREE_MB = 300


class Check:
    def __init__(self, cid, title, status, detail, fix=None, fix_label="", manual=""):
        self.id, self.title, self.status, self.detail, self.fix, self.fix_label, self.manual = cid, title, status, detail, fix, fix_label, manual

    def as_dict(self):
        return dict(id=self.id, title=self.title, status=self.status, detail=self.detail, fix=self.fix, manual=self.manual)


class Ctx:
    """بيئة الفحص؛ تُستبدل دوالها في الاختبار."""
    def __init__(self, app_dir=None, backups=None):
        self.app_dir = app_dir or default_dir()
        self.backups = backups or default_backups(self.app_dir)
        self.now = datetime.now
        self.windows = platform.system() == "Windows"

    def drivers(self):
        import pyodbc
        return list(pyodbc.drivers())

    def services(self):
        """[(الاسم، الحالة)] لخدمات SQL Server."""
        if not self.windows:
            return None
        out = subprocess.run(["sc", "query", "type=", "service", "state=", "all"], capture_output=True, text=True, timeout=25, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout
        res = []
        for blk in out.split("SERVICE_NAME:")[1:]:
            name = blk.split("\n", 1)[0].strip()
            m = re.search(r"STATE\s*:\s*\d+\s+(\w+)", blk)
            if re.match(r"^(MSSQL\$|MSSQLSERVER$)", name):
                res.append((name, m.group(1) if m else "?"))
        return res

    def start_service(self, name):
        r = subprocess.run(["net", "start", name], capture_output=True, text=True, timeout=90, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        return r.returncode == 0, (r.stdout + r.stderr).strip()[-300:]

    def tcp(self, host, port, timeout=4):
        socket.create_connection((host, int(port)), timeout=timeout).close()

    def free_mb(self, path):
        return shutil.disk_usage(path).free // (1024 * 1024)

    def machine_id(self):
        from zkapp import license as lic
        return lic.machine_id()

    def license_text(self):
        try:
            return open(os.path.join(self.app_dir, "license.dat"), encoding="ascii").read().strip()
        except OSError:
            return ""


def default_dir():
    return os.environ.get("ZK_DESK_DIR") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4")


def default_backups(app_dir):
    if os.environ.get("ZK_DESK_DIR"):
        return os.path.join(app_dir, "backups")
    return os.path.join(os.path.expanduser("~"), "Documents", "ZKAttendanceBackups")


def _json(path):
    try:
        v = json.load(open(path, encoding="utf-8"))
        return v if isinstance(v, dict) else None
    except (OSError, ValueError):
        return None


# ------------------------------------------------------------------ الفحوصات
def c_folder(x):
    d = x.app_dir
    if not os.path.isdir(d):
        return Check("folder", "مجلد بيانات البرنامج", WARN, "المجلد غير موجود (طبيعي إن لم يُشغَّل البرنامج بعد): " + d, "mkdir", "إنشاء المجلد")
    try:
        t = os.path.join(d, ".doctor-w"); open(t, "w").write("x"); os.remove(t)
    except OSError as e:
        return Check("folder", "مجلد بيانات البرنامج", FAIL, "لا يمكن الكتابة في المجلد: %s" % e, manual="شغّل البرنامج كمسؤول أو أعد صلاحية الكتابة للمجلد: " + d)
    return Check("folder", "مجلد بيانات البرنامج", OK, d)


def c_disk(x):
    p = x.app_dir if os.path.isdir(x.app_dir) else os.path.dirname(x.app_dir.rstrip("\\/")) or "."
    try:
        mb = x.free_mb(p)
    except OSError:
        return Check("disk", "مساحة القرص", WARN, "تعذّر قياس المساحة")
    if mb < MIN_FREE_MB:
        return Check("disk", "مساحة القرص", FAIL, "المتبقي %d MB فقط — النسخ الاحتياطي وقاعدة البيانات قد يفشلان." % mb, manual="أفرغ مساحة على القرص (لا تقل عن %d MB)." % MIN_FREE_MB)
    return Check("disk", "مساحة القرص", OK, "المتبقي %d MB" % mb)


def c_config(x):
    cf, kf = os.path.join(x.app_dir, "conn.json"), os.path.join(x.app_dir, "dbkey.json")
    has_c, has_k = os.path.exists(cf), os.path.exists(kf)
    if not has_c and not has_k:
        return Check("config", "إعدادات قاعدة البيانات", WARN, "لا توجد إعدادات — سيطلب البرنامج إعداد القاعدة عند أول فتح (طبيعي على جهاز جديد).")
    bad = []
    c = _json(cf) if has_c else None
    k = _json(kf) if has_k else None
    if has_c and not (c and (c.get("kind") == "sqlite" and c.get("file") or c.get("server") and c.get("database") and c.get("cred"))):
        bad.append("conn.json تالف")
    if has_k and not (k and len(k) >= 2):
        bad.append("dbkey.json تالف")
    if has_c != has_k:
        bad.append("أحد الملفين ناقص (conn.json / dbkey.json)")
    if bad:
        return Check("config", "إعدادات قاعدة البيانات", FAIL, "، ".join(bad) + ".", "reset_config", "عزل الملفين التالفين",
                     "بعد العزل يفتح البرنامج بشاشة إعداد جديدة؛ ثم من «النسخ الاحتياطي ← استرجاع» أعد بياناتك بكلمة سر النسخة. لا يُحذف شيء (يُنقل إلى مجلد quarantine).")
    return Check("config", "إعدادات قاعدة البيانات", OK, "conn.json و dbkey.json سليمان.")


def _local(x):
    c = _json(os.path.join(x.app_dir, "conn.json"))
    return bool(c and c.get("kind") == "sqlite")


def c_odbc(x):
    if _local(x):
        return Check("odbc", "تعريف ODBC لـ SQL Server", OK, "غير مطلوب: البرنامج يعمل بقاعدة محلية مدمجة.")
    try:
        ds = x.drivers()
    except Exception as e:
        return Check("odbc", "تعريف ODBC لـ SQL Server", FAIL, "مكتبة pyodbc غير متاحة: %s" % e, manual="أعد تثبيت البرنامج.")
    sql = [d for d in ds if "SQL Server" in d]
    if not sql:
        return Check("odbc", "تعريف ODBC لـ SQL Server", FAIL, "لا يوجد تعريف ODBC لـ SQL Server على هذا الكمبيوتر.",
                     manual="ثبّت «Microsoft ODBC Driver 18 for SQL Server» من موقع مايكروسوفت ثم أعد الفحص.")
    return Check("odbc", "تعريف ODBC لـ SQL Server", OK, "؛ ".join(sql[:3]))


def c_service(x):
    if _local(x):
        return Check("service", "خدمة SQL Server", OK, "غير مطلوب (قاعدة محلية مدمجة).")
    try:
        svc = x.services()
    except Exception as e:
        return Check("service", "خدمة SQL Server", WARN, "تعذّر قراءة الخدمات: %s" % e)
    if svc is None:
        return Check("service", "خدمة SQL Server", OK, "غير مطلوب على هذا النظام.")
    if not svc:
        return Check("service", "خدمة SQL Server", WARN, "لا توجد خدمة SQL Server محلية (قد تكون القاعدة على جهاز آخر).")
    stopped = [n for n, s in svc if s != "RUNNING"]
    if stopped:
        return Check("service", "خدمة SQL Server", FAIL, "الخدمة متوقفة: " + "، ".join(stopped), "start_sql:" + stopped[0], "تشغيل الخدمة", "يحتاج الإصلاح تشغيل ZK Doctor «كمسؤول».")
    return Check("service", "خدمة SQL Server", OK, "تعمل: " + "، ".join(n for n, _ in svc))


def c_server(x):
    c = _json(os.path.join(x.app_dir, "conn.json"))
    if not c or not c.get("server"):
        return Check("server", "الوصول لخادم القاعدة", OK, "لا يوجد خادم مضبوط بعد.")
    host = c["server"].split("\\")[0].split(",")[0]
    if host in ("", ".", "(local)", "localhost") or host.lower().startswith("(localdb)"):
        return Check("server", "الوصول لخادم القاعدة", OK, "خادم محلي: " + c["server"])
    try:
        x.tcp(host, 1433)
        return Check("server", "الوصول لخادم القاعدة", OK, "%s:1433 يستجيب" % host)
    except OSError as e:
        return Check("server", "الوصول لخادم القاعدة", FAIL, "لا يمكن الوصول إلى %s:1433 (%s)" % (host, e), manual="تحقق من الشبكة/الجدار الناري وأن الخادم يعمل.")


def c_license(x):
    txt = x.license_text()
    if not txt:
        return Check("license", "ترخيص البرنامج", WARN, "لا يوجد ترخيص مفعّل على هذا الجهاز.", manual="رقم جهازك: %s — أرسله للمالك ليصدر لك كود التفعيل." % x.machine_id())
    try:
        from zkapp import licformat as lf
        from zkapp import license as lic
        ok, msg, info = lic.parse(txt, x.machine_id())
    except Exception as e:
        return Check("license", "ترخيص البرنامج", WARN, "تعذّر فحص الترخيص: %s" % e)
    if ok:
        return Check("license", "ترخيص البرنامج", OK, "صالح" + (" حتى %s" % info["exp"].isoformat() if info and info.get("exp") else " (دائم)"))
    if "الجهاز" in msg or "جهاز" in msg:
        return Check("license", "ترخيص البرنامج", FAIL, "الترخيص لجهاز آخر — يبدو أنك غيّرت الكمبيوتر. (%s)" % msg, "archive_license", "أرشفة الترخيص القديم",
                     "رقم هذا الجهاز: %s — أرسله للمالك لإصدار كود جديد، ثم استرجع نسختك الاحتياطية بعد التفعيل." % x.machine_id())
    return Check("license", "ترخيص البرنامج", FAIL, msg, manual="رقم جهازك: %s — راجع المالك." % x.machine_id())


def inspect_backup(path):
    """فحص بنيوي لملف .zkbak دون كلمة السر. يرجع (سليم؟، السبب)."""
    try:
        sz = os.path.getsize(path)
        with open(path, "rb") as f:
            head = f.read(len(MAGIC))
        if sz < 45:
            return False, "الملف صغير جداً (%d بايت)" % sz
        if head != MAGIC:
            return False, "ليس ملف نسخة احتياطية صالحاً"
        return True, "%d KB" % max(1, sz // 1024)
    except OSError as e:
        return False, str(e)


def c_backups(x):
    d = x.backups
    if not os.path.isdir(d):
        return Check("backups", "النسخ الاحتياطية", WARN, "لا يوجد مجلد نسخ احتياطية بعد. أنشئ نسخة من «النسخ الاحتياطي» داخل البرنامج.")
    files = sorted((f for f in os.listdir(d) if f.lower().endswith(".zkbak")), key=lambda f: os.path.getmtime(os.path.join(d, f)))
    if not files:
        return Check("backups", "النسخ الاحتياطية", WARN, "المجلد فارغ: " + d + " — لا توجد أي نسخة احتياطية!")
    bad = [(f, r) for f in files for ok, r in [inspect_backup(os.path.join(d, f))] if not ok]
    last = datetime.fromtimestamp(os.path.getmtime(os.path.join(d, files[-1])))
    age = (x.now() - last).days
    if bad:
        return Check("backups", "النسخ الاحتياطية", FAIL, "%d نسخة تالفة من %d: %s" % (len(bad), len(files), "، ".join("%s (%s)" % b for b in bad[:3])), "quarantine_backups", "عزل النسخ التالفة",
                     "النسخ التالفة تُنقل إلى مجلد quarantine ولا تُحذف.")
    if age > 7:
        return Check("backups", "النسخ الاحتياطية", WARN, "%d نسخة سليمة، لكن آخر نسخة منذ %d يوماً (%s)." % (len(files), age, last.strftime("%Y-%m-%d")), manual="أنشئ نسخة جديدة من البرنامج. (النسخة التلقائية تحدث عند إغلاق البرنامج.)")
    return Check("backups", "النسخ الاحتياطية", OK, "%d نسخة سليمة، آخرها %s" % (len(files), last.strftime("%Y-%m-%d %H:%M")))


def c_clock(x):
    n = x.now()
    if n.year < 2025:
        return Check("clock", "ساعة الكمبيوتر", FAIL, "التاريخ غير منطقي (%s) — سيفسد الحضور والترخيص." % n.strftime("%Y-%m-%d"), manual="صحّح التاريخ والوقت من إعدادات ويندوز (مزامنة تلقائية).")
    d = x.backups
    try:
        newest = max((os.path.getmtime(os.path.join(d, f)) for f in os.listdir(d) if f.lower().endswith(".zkbak")), default=0)
    except OSError:
        newest = 0
    if newest and datetime.fromtimestamp(newest) > n + __import__("datetime").timedelta(days=1):
        return Check("clock", "ساعة الكمبيوتر", FAIL, "ساعة الجهاز أقدم من آخر نسخة احتياطية — يبدو أن التاريخ رُجع للخلف.", manual="صحّح التاريخ؛ الرجوع بالتاريخ يوقف الترخيص.")
    return Check("clock", "ساعة الكمبيوتر", OK, n.strftime("%Y-%m-%d %H:%M"))


def c_net(x):
    try:
        x.tcp("api.telegram.org", 443, 5)
        return Check("net", "الإنترنت وتيليجرام", OK, "api.telegram.org يستجيب.")
    except OSError as e:
        return Check("net", "الإنترنت وتيليجرام", WARN, "لا يمكن الوصول لتيليجرام (%s) — التقارير والتفعيل عبر البوت لن تعمل." % e, manual="تحقق من الإنترنت/الجدار الناري/الوكيل.")


def c_leftovers(x):
    if not os.path.isdir(x.app_dir):
        return Check("tmp", "ملفات مؤقتة", OK, "—")
    tmp = [f for f in os.listdir(x.app_dir) if f.endswith((".tmp", ".part", "-journal")) or f.startswith(".doctor-")]
    if tmp:
        return Check("tmp", "ملفات مؤقتة", WARN, "ملفات بقيت من عملية متوقفة: " + "، ".join(tmp[:5]), "clean_tmp", "نقلها للعزل")
    return Check("tmp", "ملفات مؤقتة", OK, "لا توجد.")


def c_modules(x):
    miss = []
    for m in ("PySide6", "cryptography", "pyodbc", "zk", "openpyxl"):
        try:
            __import__(m)
        except Exception:
            miss.append(m)
    if miss:
        return Check("modules", "مكونات البرنامج", FAIL, "مكونات ناقصة: " + "، ".join(miss), manual="أعد تثبيت ZK Attendance Pro من ملف التثبيت (الإصلاح يتم بإعادة التثبيت؛ البيانات لا تُمس).")
    return Check("modules", "مكونات البرنامج", OK, "كلها موجودة.")


ALL = [c_folder, c_disk, c_modules, c_config, c_odbc, c_service, c_server, c_license, c_backups, c_clock, c_net, c_leftovers]


def run_all(x=None):
    x = x or Ctx(); out = []
    for f in ALL:
        try:
            out.append(f(x))
        except Exception as e:
            out.append(Check(f.__name__[2:], f.__name__[2:], WARN, "تعذّر الفحص: %s" % e))
    return out


def score(res):
    bad = sum(1 for c in res if c.status == FAIL); warn = sum(1 for c in res if c.status == WARN)
    return max(0, 100 - bad * 25 - warn * 8)


# ------------------------------------------------------------------ الإصلاحات (لا حذف أبداً)
def _quarantine(x):
    q = os.path.join(x.app_dir, "quarantine", x.now().strftime("%Y%m%d-%H%M%S")); os.makedirs(q, exist_ok=True); return q


def apply_fix(fix, x=None):
    """ينفّذ إصلاحاً ويرجع (نجح؟، رسالة)."""
    x = x or Ctx(); name, _, arg = fix.partition(":")
    try:
        if name == "mkdir":
            os.makedirs(x.app_dir, exist_ok=True); return True, "أُنشئ المجلد."
        if name == "reset_config":
            q = _quarantine(x); n = 0
            for f in ("conn.json", "dbkey.json"):
                p = os.path.join(x.app_dir, f)
                if os.path.exists(p):
                    shutil.move(p, os.path.join(q, f)); n += 1
            return True, "نُقل %d ملف إلى %s. افتح البرنامج الآن ثم استرجع نسختك الاحتياطية." % (n, q)
        if name == "archive_license":
            p = os.path.join(x.app_dir, "license.dat")
            if not os.path.exists(p):
                return True, "لا يوجد ترخيص."
            q = _quarantine(x); shutil.move(p, os.path.join(q, "license.dat")); return True, "أُرشف الترخيص القديم؛ سيطلب البرنامج كود تفعيل لهذا الجهاز."
        if name == "quarantine_backups":
            q = os.path.join(x.backups, "quarantine"); os.makedirs(q, exist_ok=True); n = 0
            for f in os.listdir(x.backups):
                p = os.path.join(x.backups, f)
                if f.lower().endswith(".zkbak") and not inspect_backup(p)[0]:
                    shutil.move(p, os.path.join(q, f)); n += 1
            return True, "عُزلت %d نسخة تالفة إلى %s" % (n, q)
        if name == "clean_tmp":
            q = _quarantine(x); n = 0
            for f in os.listdir(x.app_dir):
                if f.endswith((".tmp", ".part", "-journal")) or f.startswith(".doctor-"):
                    shutil.move(os.path.join(x.app_dir, f), os.path.join(q, f)); n += 1
            return True, "نُقل %d ملف مؤقت." % n
        if name == "start_sql":
            ok, out = x.start_service(arg)
            return ok, ("شُغّلت الخدمة " + arg) if ok else "فشل التشغيل (شغّل Doctor كمسؤول): " + out
    except OSError as e:
        return False, "تعذّر الإصلاح: %s" % e
    return False, "إصلاح غير معروف"


def report_text(res, x=None):
    x = x or Ctx(); icon = {OK: "[ OK ]", WARN: "[ !  ]", FAIL: "[FAIL]"}
    lines = ["ZK Doctor %s — %s" % (__import__("zkdoctor").VERSION, x.now().strftime("%Y-%m-%d %H:%M")), "OS: %s | Python %s" % (platform.platform(), sys.version.split()[0]), "درجة السلامة: %d/100" % score(res), ""]
    for c in res:
        lines.append("%s %s: %s" % (icon[c.status], c.title, c.detail))
        if c.manual and c.status != OK:
            lines.append("        ← " + c.manual)
    return "\n".join(lines)


def export_report(res, out_dir, x=None):
    """تقرير تشخيص zip بلا أي أسرار (لا مفاتيح ولا قاعدة بيانات): نص التقرير + قائمة الملفات وأحجامها."""
    x = x or Ctx(); os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "ZK-Doctor-%s.zip" % x.now().strftime("%Y%m%d-%H%M"))
    inv = []
    for root in (x.app_dir, x.backups):
        if os.path.isdir(root):
            for f in sorted(os.listdir(root)):
                p = os.path.join(root, f)
                if os.path.isfile(p):
                    inv.append("%s  %d bytes  %s" % (p, os.path.getsize(p), datetime.fromtimestamp(os.path.getmtime(p)).strftime("%Y-%m-%d %H:%M")))
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("report.txt", report_text(res, x)); z.writestr("files.txt", "\n".join(inv))
    return path
