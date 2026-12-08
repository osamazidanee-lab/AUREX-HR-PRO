"""الصلاحيات: مفاتيح تفصيلية + أدوار جاهزة. المدير (role=admin أو perms='*') يملك كل شيء."""
GROUPS = [
    ("الموظفون", [("employees", "عرض الموظفين"), ("employees.edit", "إضافة/تعديل/حذف الموظفين"), ("employees.salary", "رؤية وتعديل الأجور والرواتب الأساسية")]),
    ("الهيكل والدوام", [("departments", "الأقسام"), ("shifts", "الورديات ونظام التناوب والعطل (عرض وتعديل)")]),
    ("الإجازات والسلف", [("leaves", "عرض الإجازات وتسجيلها"), ("leaves.approve", "اعتماد/رفض الإجازات"), ("loans", "السلف والقروض"), ("adjust", "المكافآت والخصومات والساعات الإضافية")]),
    ("الحضور والأجهزة", [("devices", "عرض أجهزة البصمة"), ("devices.ops", "عمليات الجهاز (سحب/إرسال/ضبط الوقت)"), ("reports", "تقارير الحضور"), ("punch.manual", "إضافة بصمة يدوية")]),
    ("الرواتب", [("payroll", "كشف الرواتب"), ("payroll.rules", "قواعد الرواتب (تأمين/ضريبة/رصيد الإجازة)")]),
    ("الإدارة", [("export", "التصدير (Excel/PDF/CSV)"), ("users", "المستخدمون والصلاحيات"), ("audit", "سجل التدقيق"), ("license", "صفحة الترخيص"), ("backup", "النسخ الاحتياطي والاسترجاع"), ("automation", "التقارير الآلية (تيليجرام) والسحب التلقائي")]),
]
ALL = [k for _, items in GROUPS for k, _ in items]
LABEL = {k: t for _, items in GROUPS for k, t in items}

ROLES = {
    "admin": ("مدير النظام (كل شيء)", ["*"]),
    "hr": ("مدير موارد بشرية", ["employees", "employees.edit", "employees.salary", "departments", "shifts", "leaves", "leaves.approve", "loans", "adjust", "reports", "punch.manual", "export", "devices"]),
    "accountant": ("محاسب رواتب", ["employees", "employees.salary", "reports", "payroll", "payroll.rules", "loans", "adjust", "export"]),
    "supervisor": ("مشرف حضور", ["employees", "shifts", "leaves", "devices", "devices.ops", "reports", "punch.manual"]),
    "viewer": ("مشاهدة فقط", ["employees", "reports", "devices"]),
    "custom": ("مخصّص", []),
}


def parse(user):
    if not user:
        return set()
    if user.get("role") == "admin" or str(user.get("perms", "")).strip() == "*":
        return {"*"}
    return {p for p in str(user.get("perms", "")).split(",") if p}


def can(granted, key):
    return "*" in granted or key in granted


def role_perms(role):
    p = ROLES.get(role, ("", []))[1]
    return "*" if p == ["*"] else ",".join(p)
