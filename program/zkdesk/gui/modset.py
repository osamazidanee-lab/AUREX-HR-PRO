"""100.53.0 — إعدادات كل قسم جوّا قسمه، بنفس شكل «الإعدادات» العامة (قائمة جانبية، رأس أبيض، شريط حفظ وتراجع):
«الرواتب ‹ إعدادات الرواتب»، «الحضور ‹ إعدادات الحضور»، «الأجهزة ‹ إعدادات الأجهزة».
كل إعداد إله مكان واحد بس بالبرنامج: النظام المالي انتقل من الإعدادات العامة للرواتب، رصيد الإجازة وطريقة عدّها
انتقلوا من «قواعد الرواتب» للحضور، والسحب التلقائي وتيليجرام وتطبيق الموظفين صاروا بإعدادات الأجهزة."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QCheckBox, QFrame, QHBoxLayout, QLabel, QSpinBox, QVBoxLayout, QWidget

from ..i18n import T
from .pages import Page
from .setcenter import SettingsBody

# القسم: (العنوان، الشرح، [(مفتاح، أيقونة، العنوان، الشرح، النوع)]). النوع: finance / leave / embed:<مفتاح صفحة>
PROFILES = {
    "payroll": ("إعدادات الرواتب", "العملة والتقريب، الضريبة والضمان، الإضافي والخصومات، السلف والاعتماد", "الرواتب",
                [("finance", "money", "إعدادات الرواتب", "العملة، الضريبة، الإضافي، السلف، الاعتماد", "finance")]),
    "attendance": ("إعدادات الحضور", "رصيد الإجازة السنوية وطريقة احتسابها", "الحضور",
                   [("leave", "leave", "الإجازات", "الرصيد السنوي وطريقة العدّ", "leave")]),
    "devices": ("إعدادات الأجهزة", "السحب التلقائي، ضبط الساعة، تقارير تيليجرام، وتطبيق الموظفين", "الأجهزة",
                [("auto", "sync", "السحب وتيليجرام", "السحب، ضبط الساعة، التقارير والتنبيهات", "embed:auto"),
                 ("appctl", "phone", "تطبيق الموظفين", "الصلاحيات، الاستراحة، الإذن، التذكيرات", "embed:appctl")]),
}


def make_leave(win, repo, changed):
    """رصيد الإجازة السنوية وطريقة عدّها (كانوا بصفحة «قواعد الرواتب»)."""
    from . import setfin
    from .. import perms
    w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(12)
    granted = getattr(win, "granted", None)
    w.can_edit = granted is None or perms.can(granted, "payroll.rules")
    w.days = QSpinBox(); w.days.setRange(0, 90); w.days.setSuffix(T(" يوم")); w.days.setMinimumWidth(110); w.days.setLayoutDirection(Qt.LeftToRight)
    from .empui import Switch
    w.workdays = Switch(True)
    rows = [setfin.FinRow("leave", "رصيد الإجازة السنوية", "عدد أيام الإجازة لكل موظف بالسنة", w.days, "annual leave balance"),
            setfin.FinRow("cal", "الإجازة تنحسب بأيام الدوام", "بدون العطلة الأسبوعية والعطل الرسمية", w.workdays, "work days calendar")]
    setfin._box(w, v, "الإجازة السنوية", "تُطبَّق على كل الموظفين", "leave", rows)
    if not w.can_edit:
        no = QLabel(T("للعرض فقط: تعديل الإجازات يتطلب صلاحية «إعدادات الرواتب»."))
        no.setStyleSheet("color:#B45309;font-weight:800;background:transparent"); v.addWidget(no)
        w.days.setEnabled(False); w.workdays.setEnabled(False)
    v.addStretch()

    def read():
        return (int(repo.num_setting("annual_days", 21)), repo.setting("leave_count", "work") != "calendar")
    w.read = read
    w.snapshot = lambda: (w.days.value(), w.workdays.isChecked())

    def restore(t):
        w.days.setValue(int(t[0])); w.workdays.setChecked(bool(t[1]))
    w.restore = restore

    def save():
        if not w.can_edit:
            return []
        repo.set_setting("annual_days", w.days.value())
        repo.set_setting("leave_count", "work" if w.workdays.isChecked() else "calendar")
        try:
            by = ((getattr(win, "user", None) or {}).get("username") if win is not None else "") or ""
            repo.audit(by, "تعديل إعدادات الإجازات")
        except Exception:
            pass
        return ["annual_days", "leave_count"]
    w.save = save
    restore(read()); w.saved = w.snapshot()
    w.days.valueChanged.connect(changed); w.workdays.toggled.connect(changed)
    return w


class ModuleSettingsBody(SettingsBody):
    """نفس جسم الإعدادات العامة، بأقسام هالقسم بس (وبلا أزرار التصدير/الاستيراد العامة)."""
    TOOLS = False

    def __init__(self, win, repo, profile, start=None):
        title, sub, group, secs = PROFILES[profile]
        can = (lambda k: win.can_sec(k)) if win is not None and hasattr(win, "can_sec") else (lambda k: True)
        secs = [s for s in secs if not s[4].startswith("embed:") or can(s[4][6:])]
        self.SECTIONS = tuple((k, ic, t, s, False) for k, ic, t, s, _kind in secs)
        self.GROUPS = ((group, secs[0][0]),) if len(secs) > 1 else ()
        self.KIND = {k: kind for k, _ic, _t, _s, kind in secs}
        self.extra_eds = []
        self.title_, self.sub_ = title, sub
        super().__init__(win, repo, start if start in self.KIND else secs[0][0])
        if len(secs) == 1:                                   # قسم واحد: بلا قائمة جانبية
            self.side.hide()

    def _build(self, k):
        kind = self.KIND.get(k, "")
        if kind == "finance":
            from . import setfin
            self.fin = setfin.make_finance(self.win, self.repo, self._dirty)
            return self.fin
        if kind == "leave":
            ed = make_leave(self.win, self.repo, self._dirty); self.extra_eds.append((ed, "إعدادات الإجازات"))
            return ed
        if kind.startswith("embed:"):
            return self._embed(kind[6:])
        return QWidget()

    def _sel(self, i):
        super()._sel(i)
        if len(self.SECTIONS) == 1:                          # الرأس بيحمل اسم صفحة الإعدادات نفسها
            self.h_title.setText(T(self.title_)); self.h_sub.setText(T(self.sub_))


class ModuleSettingsPage(Page):
    """صفحة «إعدادات X» داخل قسمها بالقائمة."""
    FILL = True

    def __init__(self, repo, lc, win, profile):
        title, sub, _g, _s = PROFILES[profile]
        super().__init__(repo, lc, title, sub)
        self.win, self.profile = win, profile
        self.body = ModuleSettingsBody(win, repo, profile)
        self._head.hide(); self.body.setMinimumHeight(420); self.v.addWidget(self.body, 1)
        if win is not None:                                   # زر «رجوع» داخل الرأس الأبيض (متل الإعدادات العامة)
            from . import backnav
            b = backnav.BackButton(); b.setProperty("on_light", True); b.clicked.connect(win.go_back); b.menu_requested.connect(lambda: backnav.history_menu(win, b))
            cap = QFrame(); cap.setObjectName("backhost"); cap.setProperty("royal_fixed", True)
            cap.setStyleSheet("QFrame#backhost{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #1D2D6B,stop:1 #0E1838);border-radius:23px}")
            cl = QHBoxLayout(cap); cl.setContentsMargins(0, 0, 0, 0); cl.addWidget(b)
            self.body.hdr.layout().insertWidget(2, cap); self._backbtn = b

    def select(self, key):
        if key in self.body.keys:
            self.body.nav.setCurrentRow(self.body.keys.index(key))

    def refresh(self):
        self.body.reload()

    def confirm_leave(self):
        return self.body.confirm_leave()
