"""لغة الواجهة: عربي (افتراضي) أو إنجليزي.
المرحلة الحالية تُترجم الإطار العام (العنوان، الشريط العلوي، عناوين الأقسام والمجموعات، شاشات الدخول
والتفعيل وأول تشغيل). الشاشات الداخلية لكل قسم (الجداول والحوارات التفصيلية) تبقى بالعربية حالياً
وستُضاف تدريجياً لنفس القاموس دون أي تغيير في الكود الذي يستعمل T().
الاستعمال: من zkdesk import i18n ثم i18n.T("النص العربي الأصلي") في أي مكان بدل كتابة النص مباشرة.
"""
import os
import time as _time

_PATH = os.path.join(os.environ.get("ZK_DESK_DIR") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4"), "lang.txt")


_LANG = [None, None, 0.0]          # (المسار، اللغة، وقت القراءة) — 100.30.1


def get_lang():
    """100.30.1: T() تستدعيها لكل خلية جدول (35 ألف مرة لجدول 5000 صف) وكانت تفتح ملف اللغة كل مرة —
    تُحفظ ثانيتين (وتُحدَّث فوراً مع set_lang)."""
    now = _time.monotonic()                  # 100.39.1: بلا import داخل الدالة (تنادى لكل خلية جدول)
    if _LANG[0] == _PATH and now - _LANG[2] < 2.0:
        return _LANG[1]
    try:
        v = open(_PATH, encoding="utf-8").read().strip()
        v = v if v in ("ar", "en") else "ar"
    except OSError:
        v = "ar"
    _LANG[:] = [_PATH, v, now]
    return v


def set_lang(v):
    v = "en" if v == "en" else "ar"
    os.makedirs(os.path.dirname(_PATH), exist_ok=True)
    tmp = _PATH + ".tmp"
    open(tmp, "w", encoding="utf-8").write(v)
    os.replace(tmp, _PATH)
    _LANG[:] = [_PATH, v, __import__("time").monotonic()]
    return v


def T(ar, lang=None):
    """يرجع النص الإنجليزي إن كانت اللغة الحالية (أو lang المُمرَّرة) إنجليزية وله ترجمة، وإلا يرجع النص العربي كما هو (لا ينهار أبداً)."""
    lang = lang or get_lang()
    if lang != "en":
        return ar
    v = STRINGS.get(ar)
    if v is None:
        try:
            v = tr(ar)            # 100.16.0: رموز/مسافات محيطة، أرقام، ونصوص مركّبة — نفس ترجمة المرشّح التلقائي
        except Exception:
            v = ar
    return v


# أسماء مختصرة للإنجليزي بأماكن ضيقة (مربعات الرئيسية وعناوين بطاقاتها) بدل ما تنقص «On lea…».
SHORT_EN = {"في إجازة": "Leave", "في مهمة عمل": "Errand", "لم يبصموا": "No punch", "طلبات معلّقة": "Requests",
            "غياب بدون إذن": "Unexcused", "بصمات ناقصة": "Missing punches", "العطل القادمة": "Holidays",
            "الآن من البوابات": "From the gates", "مباشر من البوابات": "From the gates", "النظام": "System"}


def Ts(ar, lang=None):
    """مثل T() بس بالاسم الإنجليزي المختصر إذا إله اختصار (للمربعات الضيقة)."""
    if (lang or get_lang()) == "en" and ar in SHORT_EN:
        return SHORT_EN[ar]
    return T(ar, lang)


STRINGS = {
    # الشريط العلوي والعناصر العامة
    "  الرئيسية": "  Home",
    "الرئيسية": "Home",
    "العودة للشاشة الرئيسية": "Back to home",
    "نسخ احتياطي واسترجاع": "Backup & restore",
    "الوقت والتاريخ الآن": "Current time & date",
    "  نسخة": "  Backup",
    "👤 %s": "👤 %s",
    "تغيير اللغة / Switch language": "تغيير اللغة / Switch language",
    # مجموعات الشاشة الرئيسية
    "⚙️ الإعدادات العامة": "⚙️ General Settings",
    "👥 الموارد البشرية": "👥 Human Resources",
    "🕒 الحضور والبصمة": "🕒 Attendance & Devices",
    "💰 الرواتب": "💰 Payroll",
    "🛡 الإدارة": "🛡 Administration",
    "👥 الموظفون": "👥 Employees", "🕒 الدوام والحضور": "🕒 Time & attendance", "🔌 الأجهزة والربط": "🔌 Devices & links",
    "ملفات الموظفين": "Employee files", "الخطابات": "Letters", "جدول الدوام": "Schedule", "نهاية الخدمة": "End of service",
    "الإنذارات": "Warnings", "العُهد": "Custody", "تقييم الأداء": "Reviews", "الرسوم البيانية": "Charts",
    # عناوين الأقسام ووصفها
    "الموظفون": "Employees", "الملفات والرواتب": "Files & salaries",
    "الأقسام": "Departments", "هيكل الشركة": "Company structure",
    "الورديات والتناوب": "Shifts & rotation", "ثابت أو تناوب": "Fixed or rotating",
    "الإجازات": "Leaves", "طلبات وأرصدة": "Requests & balances",
    "السلف والقروض": "Loans & advances", "أقساط تلقائية": "Automatic installments",
    "مكافآت وإضافي": "Bonuses & overtime", "إضافي بسعر مستقل": "Overtime at its own rate",
    "سحب وإرسال": "Pull & push",
    "الحضور والتقارير": "Attendance & reports", "تأخير وغياب": "Lateness & absence",
    "قسائم وتصدير": "Payslips & export",
    "قواعد الرواتب": "Payroll rules", "تأمين وضريبة ورصيد": "Insurance, tax & balance",
    "المستخدمون": "Users", "الصلاحيات": "Permissions",
    "من فعل ماذا": "Who did what",
    "معلومات الجهاز": "Device info",
    "تطبيق AUREX HR PRO Mobile": "AUREX HR PRO Mobile app",
    "تقارير آلية": "Automatic reports", "تيليجرام وسحب تلقائي": "Telegram & auto-pull",
    "النسخ الاحتياطي": "Backup", "حفظ واسترجاع مشفّر": "Encrypted save & restore",
    "دليل الاستخدام": "User guide", "شرح كل شيء": "Explains everything",
    "التحديث": "Update", "تحديث البرنامج تلقائياً": "Update the app automatically",
    # الدخول وأول تشغيل
    "تسجيل الدخول": "Sign in", 
    
    "اسم المستخدم": "Username", "كلمة السر": "Password", "دخول": "Sign in", "إلغاء": "Cancel",
    "كلمة سر قاعدة البيانات": "Database password",
    # أزرار إجراءات متكررة عبر شاشات البرنامج (عبر دالة btn المشتركة)
    "إضافة": "Add", "توليد": "Generate", "حذف": "Delete",
    "➕ بصمة يدوية": "➕ Manual punch", "💾 حفظ": "💾 Save",
    "📤 تصدير": "📤 Export", "🔄 تحديث": "🔄 Refresh", "🧾 قسيمة الراتب": "🧾 Payslip",
    # أزرار صناديق الحوار المعيارية (دالة ar()) ورسائل التأكيد (say/ask)
    "موافق": "OK", "حفظ": "Save", "إغلاق": "Close", "تأكيد": "Confirm",
    # عناوين وتلميحات شاشات البرنامج الداخلية (دالة head() عبر كل صفحة)
    "لوحة التحكم": "Dashboard",
    "نظرة سريعة على حضور اليوم والأجهزة": "A quick look at today's attendance and devices",
    "إضافة وتعديل وتعطيل الموظفين — الهاتف والهوية والأجور مشفّرة": "Add, edit and disable employees — phone, ID and wages are encrypted",
    "أجهزة ZKTeco على الشبكة: اختبار الاتصال، سحب الحضور والمستخدمين، إرسال الموظفين، ضبط الوقت":
        "ZKTeco devices on the network: test the connection, pull attendance and users, push employees, set the time",
    "اختر الشهر وموظفاً (أو الكل) — تأخير، غياب، ساعات، إضافي، وتصدير Excel / PDF":
        "Pick a month and an employee (or all) — lateness, absence, hours, overtime, and Excel / PDF export",
    "بالساعة: الساعات × الأجر | شهري: الأساسي − خصم الغياب — يضاف الإضافي (بسعره الخاص إن وُجد) والبدلات والمكافآت، ويُخصم الخصومات والسلفة والتأمين والضريبة":
        "Hourly: hours × rate | Monthly: base − absence deduction — overtime (at its own rate if set), allowances and bonuses are added, while deductions, loans, insurance and tax are subtracted",
    "طلبات الإجازة واعتمادها — المعتمدة لا تُحسب غياباً، وبدون الراتب تُخصم للشهري":
        "Leave requests and their approval — approved leave doesn't count as absence, and unpaid leave is deducted for monthly staff",
    "تُخصم الأقساط تلقائياً من كشف الرواتب كل شهر حتى السداد":
        "Installments are deducted automatically from payroll every month until paid off",
    "المكافآت والخصومات والإضافي": "Bonuses, deductions & overtime",
    "ساعات إضافية يدوية بسعر مستقل عن الراتب، ومكافآت وخصومات تدخل كشف الشهر تلقائياً":
        "Manual overtime hours at a rate independent of salary, with bonuses and deductions entering the monthly payroll automatically",
    
    "حدّد لكل مستخدم ما يستطيع فعله وما لا يستطيع — الأزرار والصفحات تُقفل تلقائياً":
        "Set what each user can and can't do — buttons and pages lock automatically",
    "من فعل ماذا ومتى — آخر 300 عملية": "Who did what and when — the last 300 actions",
    "قواعد الرواتب والإجازات": "Payroll & leave rules",
    "تُطبَّق على كل كشوف الرواتب": "Applied to every payroll run",
    "النسخ الاحتياطي والإعدادات": "Backup & settings",
    "نسخ مشفّر بكلمة سر، استرجاع، نسخ تلقائي وقفل عند عدم النشاط":
        "Password-encrypted backup, restore, automatic backups and lock on inactivity",
    "شرح كل أقسام البرنامج خطوة بخطوة": "Explains every part of the app step by step",
    "التقارير الآلية والسحب التلقائي": "Automatic reports & auto-pull",
    "تقرير حضور بجدول على تيليجرام + سحب البصمات تلقائياً + تنبيه انقطاع الجهاز":
        "Scheduled attendance report on Telegram + automatic punch pulling + device-disconnect alert",
    "تطبيق AUREX HR PRO Mobile: اتصال مشفّر مباشر بهذا الكمبيوتر بكود لمرة واحدة":
        "AUREX HR PRO Mobile app: an encrypted direct connection to this computer with a one-time code",
    "فحص نسخة جديدة من AUREX HR PRO وتثبيتها": "Check for a new AUREX HR PRO version and install it",
    "مركز المساعدة": "Help center",
    "فيديوهات قصيرة لكل خطوة، ونص الشرح كاملاً": "Short videos for every step, plus the full written guide",
    # شجرة التربيط (حالة الاتصال)
    "شجرة التربيط": "Connection tree",
    "حالة اتصال كل شيء ببعضه": "How everything is connected",
    "حالة اتصال كل جزء من البرنامج ببعضه، بنظرة واحدة": "The connection status of every part of the app, at a glance",
    "حالة اتصال كل جزء من البرنامج ببعضه، وكيف يعمل من الداخل بالتفصيل": "The connection status of every part, and exactly how it works inside",
    "كيف يعمل البرنامج من الداخل — بالتفصيل": "How the app works inside — in detail",
    "الوحدة": "Component", "كيف ترتبط بالباقي": "How it connects to the rest",
    "قاعدة البيانات (SQLite محلي أو SQL Server)": "Database (local SQLite or SQL Server)",
    "كل البيانات تُخزَّن هنا؛ كل جزء تحتها يقرأ منها ويكتب فيها عبر طبقة Repo": "All data lives here; everything below reads and writes it through the Repo layer",
    "المستودع Repo (طبقة الوصول للبيانات)": "The Repo (data-access layer)",
    "كل صفحة بالبرنامج تتكلم مع القاعدة من خلاله، لا مباشرة": "Every page talks to the database through it, never directly",
    "الموظفون، الأقسام، الورديات، الأنماط": "Employees, departments, shifts, patterns",
    "الجداول الأساسية؛ منها تُبنى كل الحسابات": "The core tables; every calculation is built from them",
    "الحضور (Punches)": "Attendance (punches)",
    "تُسحب من الأجهزة أو تُدخل يدوياً، وتُحسب منها كل التقارير والرواتب": "Pulled from devices or entered manually; every report and payroll run is computed from it",
    "الإجازات، السلف، المكافآت والخصومات": "Leaves, loans, bonuses & deductions",
    "تدخل حساب كشف الرواتب الشهري تلقائياً": "Feed automatically into the monthly payroll calculation",
    "كشف الرواتب": "Payroll",
    "يُحسب من الحضور + الإجازات + السلف + المكافآت + قواعد الرواتب معاً، لحظة الطلب": "Computed on demand from attendance + leaves + loans + bonuses + payroll rules together",
    "المستخدمون والصلاحيات": "Users & permissions",
    "تتحكم بأي صفحة وأي زر يظهر فعّال لكل مستخدم يدخل البرنامج": "Control which pages and buttons are active for each user who signs in",
    "سجل التدقيق": "Audit log",
    "كل عملية حساسة (دخول، حذف، تعديل راتب...) تُسجَّل هون تلقائياً": "Every sensitive action (sign-in, delete, salary edit...) is logged here automatically",
    "الإعدادات (settings/secrets)": "Settings (settings/secrets)",
    "كل مفاتيح وكلمات سر تيليجرام والجوال والنسخ الاحتياطي تُحفظ هون مشفّرة": "Every Telegram, mobile-link and backup key or password is stored here, encrypted",
    "أجهزة البصمة (ZKTeco عبر pyzk)": "Fingerprint devices (ZKTeco via pyzk)",
    "تتصل بالشبكة المحلية مباشرة من البرنامج؛ السحب/الإرسال يحدّث جدولي الموظفين والحضور بالقاعدة": "Connect over the local network directly from the app; pulling/pushing updates the employees and attendance tables",
    "السحب التلقائي والتنبيهات (automation.tick)": "Auto-pull & alerts (automation.tick)",
    "مؤقّت داخل البرنامج يعمل كل دقيقة طالما مفتوح؛ يسحب من الأجهزة ويرسل تنبيهات تيليجرام تلقائياً": "A timer inside the app that runs every minute while it's open; pulls from devices and sends Telegram alerts automatically",
    "ربط الجوال (mobile.Server)": "Mobile link (mobile.Server)",
    "خادم صغير يعمل بخيط منفصل داخل نفس البرنامج؛ تطبيق الجوال يتصل به بالشبكة المحلية (أو عبر Tailscale/فتح منفذ)، وهو بدوره يقرأ ويكتب بنفس القاعدة عبر Repo": "A small server on its own thread inside the same app; the mobile app connects to it over the local network (or via Tailscale/port forwarding), and it in turn reads and writes the same database through the Repo",
    "تقارير تيليجرام (tgreport)": "Telegram reports (tgreport)",
    "يقرأ من القاعدة فقط، ويرسل عبر الإنترنت لبوت تيليجرام المضبوط بالإعدادات": "Only reads from the database, and sends over the internet to the Telegram bot configured in settings",
    "الترخيص (licensing.Licensing)": "License (licensing.Licensing)",
    "يتحقق عند كل فتح للبرنامج؛ يتحكم بحدود عدد الموظفين والأجهزة المسموحة، ولا يلمس بيانات القاعدة": "Checked every time the app opens; controls the allowed employee/device limits, and never touches database data",
    "التحديث التلقائي (selfupdate)": "Auto-update (selfupdate)",
    "الوحيد اللي يتصل بالإنترنت خارج الشبكة المحلية دايماً؛ يقرأ ملف الإصدار من مستودع التحديث على GitHub (إن ضُبط) ويُنزّل المثبّت الجديد فقط عند الموافقة": "The only part that always reaches the internet beyond the local network; reads the version file from the configured update repo (if set) and downloads the new installer only on approval",
    "النسخ الاحتياطي (backup)": "Backup (backup)",
    "ينسخ أو يستعيد ملف القاعدة نفسه مباشرة (مشفّراً بكلمة سر)؛ لا علاقة له بالأجهزة أو الإنترنت": "Backs up or restores the database file itself directly (password-encrypted); unrelated to devices or the internet",
    "🛠 إصلاح ملفات النظام": "🛠 Repair system files",
    "سيُعاد التحقق من كل جداول قاعدة البيانات وملفات البرنامج، ويُصلَح أي نقص تلقائياً، بلا حذف أي بيانات موجودة عندك. متابعة؟":
        "Every database table and app file will be re-checked, and anything missing fixed automatically, without deleting any of your existing data. Continue?",
    "تم التحقق من كل جداول القاعدة وإصلاح أي نقص فيها": "Every database table was checked and anything missing was fixed",
    "تعذّر فحص/إصلاح الجداول: %s": "Couldn't check/fix the tables: %s",
    "ملف قاعدة البيانات سليم": "The database file is healthy",
    "فيه مشكلة بملف القاعدة - يُنصح بعمل نسخة احتياطية فوراً والتواصل مع الدعم": "There's a problem with the database file - back it up right away and contact support",
    "تعذّر فحص سلامة ملف القاعدة: %s": "Couldn't check the database file's health: %s",
    "مجلدات البرنامج موجودة وسليمة": "The app's folders exist and are fine",
    "تعذّر التأكد من مجلدات البرنامج: %s": "Couldn't confirm the app's folders: %s",
    "إصلاح ملفات النظام": "Repair system files",
    # عناوين نوافذ الحوار (setWindowTitle) غير المغطاة سابقاً
    "إنشاء قاعدة البيانات": "Create the database", "فتح قاعدة البيانات": "Open the database",
    "تفعيل البرنامج": "Activate the app",
    "كلمة سر النسخ الاحتياطي": "Backup password",
    "إنشاء حساب المدير": "Create the admin account", "البرنامج مقفل - أدخل كلمة السر": "The app is locked - enter the password",
    "إجازة جديدة": "New leave", "سلفة / قرض": "Loan / advance", "مكافأة / خصم / ساعات إضافية": "Bonus / deduction / overtime",
    "مستخدم": "User", "مستخدم جديد": "New user",
    "بيانات الموظف": "Employee data", "موظف جديد": "New employee",
    "بطاقة الموظف — %s": "Employee card — %s",
    "قسم": "Department", "اسم القسم": "Department name", "الاسم الإنجليزي": "English name", "المدير": "Manager",
    "وردية": "Shift", "العطل الرسمية": "Public holidays", "جهاز بصمة": "Fingerprint device", "إضافة بصمة يدوية": "Add a manual punch",
    "أنظمة التناوب": "Rotation patterns", "نظام تناوب": "Rotation pattern",
    "🔄 فحص الاتصال الآن": "🔄 Check connections now",
    "قاعدة البيانات": "Database",
    "متصلة (البرنامج مفتوح ويعمل عليها الآن)": "Connected (the app is open and using it right now)",
    "متصلة": "Connected",
    "الترخيص": "License",
    "نشط — حتى %s": "Active — until %s",
    "دائم": "Permanent",
    "غير مفعّل": "Not activated",
    "أجهزة البصمة": "Fingerprint devices",
    "لا يوجد جهاز مضاف بعد": "No device added yet",
    "جهاز: %s": "Device: %s",
    "آخر سحب": "Last pull",
    "لم يُسحب بعد": "Not pulled yet",
    "محلي": "local",
    "ربط الجوال": "Mobile link",
    "يعمل على %s — %d جهاز مرتبط": "Running on %s — %d device(s) linked",
    "مفعّل في الإعدادات لكن الخادم متوقف": "Enabled in settings but the server isn't running",
    "تقارير تيليجرام": "Telegram reports",
    "مضبوط، لا يوجد خطأ مسجّل": "Configured, no error recorded",
    "غير مضبوط": "Not configured",
    "نسخة البرنامج": "App version",
}


# ---------------------------------------------------------------- ترجمة تلقائية للواجهة (10.2)
# قاموس موسّع في i18n_en.py + مرشّح أحداث عام يترجم نصوص الأدوات (أزرار/عناوين/رؤوس جداول/تلميحات) عند ظهورها
# بدل لفّ كل نص بـ T() يدوياً. أي نص بلا ترجمة يبقى كما هو (عربي) فلا ينكسر شيء.
import re as _re

try:
    from .i18n_en import EXTRA as _EXTRA
    for _k, _v in _EXTRA.items():
        STRINGS.setdefault(_k, _v)
except ImportError:
    pass

_LEAD = _re.compile(r"^([^\w؀-ۿ%]*)(.*?)([^\w؀-ۿ%]*)$", _re.S)


_NUM = _re.compile(r"\d+(?:[.,:/-]\d+)*")
_AR = _re.compile("[؀-ۿ]")
_SEP = _re.compile(r"(\n|\s+[—|·←]\s+|:\s+|،\s+|\s{2,}|(?<=[.؟!])\s+)")
_TAG = _re.compile(r"(<[^>]+>|&nbsp;)")
_WORDS = ("السبت", "الأحد", "الاثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "يناير", "فبراير", "مارس", "أبريل", "مايو", "يونيو", "يوليو", "أغسطس", "سبتمبر",
          "أكتوبر", "نوفمبر", "ديسمبر", "كانون الثاني", "شباط", "آذار", "نيسان", "أيار", "حزيران", "تموز", "آب", "أيلول", "تشرين الأول", "تشرين الثاني", "كانون الأول")
_WORD_RE = _re.compile("(?<![؀-ۿ])(" + "|".join(sorted(_WORDS, key=len, reverse=True)) + ")(?![؀-ۿ])")
_cache = {}


_LEAD_ONLY = _re.compile(r"^([^\w؀-ۿ%]*)(.*)$", _re.S)
_VAR = _re.compile(r"%[-0-9.]*[dsgf]|\d+(?:[.,:/-]\d+)*")

for _k in list(STRINGS):                      # صيغة بلا الرموز/النقاط المحيطة لكل مفتاح («🔍 ابحث…» و«ابحث» سواء)
    _m = _LEAD.match(_k)
    if _m and _m.group(2) and _m.group(2) != _k and _AR.search(_m.group(2)):
        _mv = _LEAD.match(STRINGS[_k])
        STRINGS.setdefault(_m.group(2), _mv.group(2) if _mv and _mv.group(2) else STRINGS[_k])

try:                                          # 100.52.0: نصوص الواجهة الموحّدة (بلا رموز تعبيرية وبفصحى) تلاقي نفس ترجمتها القديمة
    from . import langfix as _langfix
    _langfix.extend(STRINGS)
except Exception:                             # pragma: no cover
    pass


def _exact(s):
    v = STRINGS.get(s) or STRINGS.get(s.strip())
    if v:
        return v
    m = _LEAD.match(s)
    if m and m.group(2) and m.group(2) in STRINGS:
        return m.group(1) + STRINGS[m.group(2)] + m.group(3)
    m = _LEAD_ONLY.match(s)                                   # رمز بالبداية فقط («☀️ نهاري (يدوي)»)
    if m and m.group(1) and m.group(2).strip() in STRINGS:
        return m.group(1) + STRINGS[m.group(2).strip()]
    return None


def _one(s):
    """ترجمة نص كامل: مطابق، أو مطابق بعد استبدال الأرقام/خانات التنسيق بـ «#» (مثل «يُعرض 24 من 24 موظف» و«%d تنبيه»)."""
    v = _exact(s)
    if v:
        return v
    nums = _VAR.findall(s)
    if nums:
        v = _exact(_VAR.sub("#", s))
        if v and v.count("#") == len(nums):
            it = iter(nums)
            return _re.sub("#", lambda _m: next(it), v)
    return None


_LEVELS = [_re.compile(x) for x in (r"(\n)", r"(\s{2,}|\s+\|\s+)", r"(\s+[—←]\s+)", r"(\s+·\s+)", r"(:\s+)", r"((?<=[.؟!])\s+)", r"(،\s+)")]


def _plain(s, lvl=0):
    """نص مركّب: يُجرَّب كاملاً أولاً، ثم يُقسَّم على الفواصل من الأقوى للأضعف ويُترجم كل جزء وحده."""
    if not _AR.search(s):
        return s
    v = _one(s)
    if v:
        return v
    for i in range(lvl, len(_LEVELS)):
        parts = _LEVELS[i].split(s)
        if len(parts) > 1:
            return "".join((", " if p.strip() == "،" else p) if (j % 2) else _plain(p, i + 1) for j, p in enumerate(parts))
    return _words(s)


_TAIL = _re.compile(r"^(.*?[؀-ۿ])(\s+)((?:(?:%s)|[\d\s\-–/.,→])+)$" % "|".join(sorted(_WORDS, key=len, reverse=True)), _re.S)


def _words(s):
    """تواريخ مثل «السبت 12 ديسمبر 2026»: تُترجم فقط إن كانت كل كلماتها العربية أيام/أشهر. و«السبت 0 موظف» = يوم + باقٍ معروف،
    و«خريطة حضور كانون الأول 2026» = نص معروف + تاريخ."""
    if len(s) < 60 and not _AR.search(_WORD_RE.sub("", s)):
        return _WORD_RE.sub(lambda m: STRINGS.get(m.group(1), m.group(1)), s)
    m = _re.match(r"^(\s*)(%s)(\s+)(.+)$" % "|".join(_WORDS[:7]), s, _re.S)
    if m:
        rest = _one(m.group(4))
        if rest:
            return m.group(1) + STRINGS.get(m.group(2), m.group(2)) + m.group(3) + rest
    m = _TAIL.match(s)
    if m and _AR.search(m.group(3)):
        head = _one(m.group(1))
        if head:
            return head + m.group(2) + _WORD_RE.sub(lambda x: STRINGS.get(x.group(1), x.group(1)), m.group(3))
    return s


HEAD_EN = {"اليوم": "Day"}                       # عنوان عمود: «اليوم» = اسم اليوم، مش «Today»


def th(s):
    """ترجمة عنوان عمود جدول (نفس tr مع استثناءات معنى العنوان)."""
    return HEAD_EN.get(s, s) if get_lang() == "en" and s in HEAD_EN else tr(s)


def tr(s):
    """يترجم نصاً عربياً إن وُجدت ترجمة (مع إبقاء الرموز/الإيموجي والمسافات المحيطة). يدعم الأرقام المتغيّرة،
    النصوص المركّبة بفواصل (— · : ، سطر جديد)، ونصوص HTML (يترجم ما بين الوسوم)."""
    if not s or not _AR.search(s):
        return s
    v = _cache.get(s)
    if v is not None:
        return v
    if "<" in s or "&nbsp;" in s:
        m2 = _re.match(r"^<b>(.*)</b>$", s.strip(), _re.S)
        if m2 and m2.group(1) in STRINGS:
            v = "<b>%s</b>" % STRINGS[m2.group(1)]
        else:
            v = "".join(p if (i % 2) else _plain(p) for i, p in enumerate(_TAG.split(s)))
    else:
        v = _plain(s)
    if len(_cache) > 20000:
        _cache.clear()
    _cache[s] = v
    return v


def install_auto(app):
    """يركّب المرشّح العام (عند اللغة الإنجليزية فقط)."""
    if get_lang() != "en":
        return None
    from PySide6.QtCore import QEvent, QObject
    from PySide6.QtWidgets import (QAbstractButton, QComboBox, QDoubleSpinBox, QGroupBox, QLabel, QLineEdit, QListWidget, QPlainTextEdit, QSpinBox, QTabBar, QTableWidget,
                                   QWidget)

    class _Auto(QObject):
        def eventFilter(self, obj, ev):
            if ev.type() == QEvent.Show and isinstance(obj, QWidget):
                try:
                    fix(obj)
                except RuntimeError:
                    pass
            return False

    def setif(getter, setter):
        v = getter(); n = tr(v)
        if n != v:
            setter(n)

    def fix(w):
        if w.property("no_tr"):                              # 100.39.1: نص مش للترجمة (أول حرف من اسم المستخدم «م» كان يطلع «#»)
            return
        if w.isWindow():
            setif(w.windowTitle, w.setWindowTitle)
        setif(w.toolTip, w.setToolTip)
        if isinstance(w, QAbstractButton):
            setif(w.text, w.setText)
        elif isinstance(w, QLabel):
            if w.text():
                setif(w.text, w.setText)
        elif isinstance(w, QGroupBox):
            setif(w.title, w.setTitle)
        elif isinstance(w, (QLineEdit, QPlainTextEdit)):
            setif(w.placeholderText, w.setPlaceholderText)
        elif isinstance(w, (QSpinBox, QDoubleSpinBox)):          # 100.39.1: لاحقة/بادئة الأرقام («30 دقيقة»، «0 يوم»)
            setif(w.suffix, w.setSuffix); setif(w.prefix, w.setPrefix); setif(w.specialValueText, w.setSpecialValueText)
        elif isinstance(w, QComboBox):
            for i in range(w.count()):
                n = tr(w.itemText(i))
                if n != w.itemText(i):
                    w.setItemText(i, n)
        elif isinstance(w, QTabBar):
            for i in range(w.count()):
                n = tr(w.tabText(i))
                if n != w.tabText(i):
                    w.setTabText(i, n)
        elif isinstance(w, QListWidget):
            for i in range(w.count()):
                it = w.item(i); n = tr(it.text())
                if n != it.text():
                    it.setText(n)
        elif isinstance(w, QTableWidget):
            for j in range(w.columnCount()):
                it = w.horizontalHeaderItem(j)
                if it is not None and th(it.text()) != it.text():
                    it.setText(th(it.text()))
    from PySide6.QtCore import QTimer

    def paint_attrs(w):
        """عناصر مرسومة يدوياً (بلاطات الرئيسية وشريط الحالات): نصوصها خصائص عادية لا يراها المرشّح."""
        ch = False
        for a in ("title", "hint", "sub", "label"):
            v = getattr(w, a, None)
            if isinstance(v, str) and v:
                n = tr(v)
                if n != v:
                    setattr(w, a, n); ch = True
        if ch:
            QWidget.update(w)

    def cells(t):
        """خلايا الجداول غير القابلة للتحرير: تُترجم فقط الخلايا المطابقة تماماً لمصطلح معروف (حاضر، غائب…)."""
        if t.editTriggers() != QTableWidget.NoEditTriggers:
            return
        for r in range(min(t.rowCount(), 300)):
            for c in range(t.columnCount()):
                it = t.item(r, c)
                if it is not None:
                    v = it.text()
                    if v and len(v) < 60 and _AR.search(v):
                        n = _cache.get("\0" + v)
                        if n is None:
                            n = _one(v) or _words(v); _cache["\0" + v] = n
                        if n != v:
                            it.setText(n)

    def sweep():
        """النصوص التي تتغيّر بعد الظهور (عدادات، حالات، جداول): مرور خفيف كل ثانية ونصف على الظاهر فقط."""
        try:
            for top in app.topLevelWidgets():
                if not top.isVisible():
                    continue
                fix(top); paint_attrs(top)
                for w in top.findChildren(QWidget):
                    if w.isVisible():
                        fix(w); paint_attrs(w)
                        if isinstance(w, QTableWidget):
                            cells(w)
        except RuntimeError:
            pass
    flt = _Auto(app); app.installEventFilter(flt); app._auto_tr = flt
    flt.sweep = sweep; flt.timer = QTimer(flt); flt.timer.timeout.connect(sweep); flt.timer.start(1500)
    return flt


def export_tr(title, headers, rows):
    """100.51.1: ملفات التصدير (Excel/PDF/CSV) بالوضع الإنجليزي كانت تطلع عربي بالكامل (العنوان والأعمدة و«راحة»/«عطلة رسمية»...)
    — نفس قاعدة الشاشة: العنوان والأعمدة تُترجم، والخلايا القصيرة المطابقة لمصطلح معروف فقط."""
    if get_lang() != "en":
        return title, headers, rows

    def cell(v):
        if isinstance(v, str) and v and len(v) < 60 and _AR.search(v):
            n = _cache.get("\0" + v)
            if n is None:
                n = _one(v) or _words(v); _cache["\0" + v] = n
            return n
        return v
    return tr(title), [th(h) if isinstance(h, str) else h for h in headers], [tuple(cell(c) for c in r) for r in rows]
