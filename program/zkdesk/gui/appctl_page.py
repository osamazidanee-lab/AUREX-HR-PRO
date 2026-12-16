"""صفحة «تحكم تطبيق الموظفين» (10.9.0): صلاحيات الخدمات حسب الدور، واستثناءات لكل موظف،
وإعدادات البصمات والاستراحة والإذن والعدّاد والتذكيرات. التغييرات تصل الجوالات مع المزامنة التالية."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFormLayout, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QScrollArea, QSpinBox,
                               QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget, QAbstractItemView)
from .. import appctl
from . import glassui
from .pages import Page, icon_btn, rtl_form, say
from ..i18n import T, get_lang

LAV1, LAV2 = "#7B6CB8", "#B3A6D6"           # هوية تطبيق الموظفين (لافندر وحليب)
OVER_CHOICES = [("role", "حسب الدور"), ("add", "مسموح له دائماً"), ("del", "ممنوع عنه دائماً")]

# أقسام الإعدادات كما في التصميم: (العنوان، الأيقونة، المفاتيح)
CFG_GROUPS = [("البصمات الظاهرة للموظف", "finger", ["punch_sound", "bio_confirm"]),
              ("الاستراحة", "shift", ["break_count", "break_min", "break_alert", "break_paid", "break_over_late"]),
              ("الخروج بإذن", "leave", ["errand_approval", "errand_max_min", "errand_month_max"]),
              ("العدّاد والتذكيرات", "pending", ["counter", "remind_before", "remind_end", "remind_none"])]


def _check(on):
    it = QTableWidgetItem(); it.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled); it.setCheckState(Qt.Checked if on else Qt.Unchecked); it.setTextAlignment(Qt.AlignCenter)
    return it


class AppControlPage(Page):
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "تحكم تطبيق الموظفين", "الصلاحيات والإعدادات التي تصل جوالات الموظفين")
        self.win = win; self._head.hide(); self.v.setSpacing(10)
        self.v.addWidget(glassui.banner("تحكم تطبيق الموظفين", "حدّد من يرى كل خدمة، وكيف تعمل البصمات والاستراحة والإذن — تصل التغييرات للجوالات مع المزامنة التالية", "phone", LAV1, LAV2))
        bar = QHBoxLayout(); bar.addStretch()
        bar.addWidget(icon_btn("حفظ وإرسال للجوالات", self.save, "save", "", "", perm="automation", primary=True)); self.v.addLayout(bar)

        scroll = QScrollArea(); scroll.setWidgetResizable(True); scroll.setFrameShape(QScrollArea.NoFrame)
        body = QWidget(); bv = QVBoxLayout(body); bv.setContentsMargins(0, 0, 0, 0); bv.setSpacing(12); scroll.setWidget(body); self.v.addWidget(scroll, 1)

        top = QHBoxLayout(); top.setSpacing(12); bv.addLayout(top)
        # ---- صلاحيات الأدوار
        f, lv = glassui.section("صلاحيات الأدوار", "shield", "تسجيل الدخول والخروج والتعاميم متاحة للجميع دائماً")
        self.roles_t = QTableWidget(len(appctl.SERVICES), len(appctl.ROLES))
        self.roles_t.setHorizontalHeaderLabels([T(n) for _, n in appctl.ROLES]); self.roles_t.setVerticalHeaderLabels([T(n) for _, n in appctl.SERVICES])
        self.roles_t.horizontalHeader().setSectionResizeMode(QHeaderView.Stretch); self.roles_t.setSelectionMode(QAbstractItemView.NoSelection)
        glassui.table_style(self.roles_t); self.roles_t.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lv.addWidget(self.roles_t); lv.addStretch(); top.addWidget(f, 3)

        # ---- استثناءات لموظف
        f2, ev = glassui.section("دور واستثناءات لموظف", "emp", "الاستثناء يتقدّم على صلاحيات الدور")
        self.emp = QComboBox(); self.emp.currentIndexChanged.connect(self.load_emp); ev.addWidget(self.emp)
        rr = QHBoxLayout(); rr.addWidget(QLabel(T("الدور"))); self.role = QComboBox(); [self.role.addItem(T(n), k) for k, n in appctl.ROLES]; rr.addWidget(self.role, 1); ev.addLayout(rr)
        grid = QGridLayout(); grid.setHorizontalSpacing(10); grid.setVerticalSpacing(6); self.over = {}
        for i, (k, n) in enumerate(appctl.SERVICES):
            cb = QComboBox(); [cb.addItem(T(t), v) for v, t in OVER_CHOICES]; self.over[k] = cb
            grid.addWidget(QLabel(T(n)), i, 0); grid.addWidget(cb, i, 1)
        grid.setColumnStretch(1, 1); ev.addLayout(grid)
        eb = QHBoxLayout(); eb.addStretch(); eb.addWidget(icon_btn("حفظ للموظف", self.save_emp, "check", "", "", perm="automation")); ev.addLayout(eb)
        self.eff = QLabel(""); self.eff.setWordWrap(True); self.eff.setObjectName("hint"); ev.addWidget(self.eff); ev.addStretch()
        top.addWidget(f2, 2)

        # ---- الإعدادات
        cg = QGridLayout(); cg.setSpacing(12); bv.addLayout(cg); self.fields = {}
        for i, (title, ic, keys) in enumerate(CFG_GROUPS):
            f3, cv = glassui.section(title, ic); form = rtl_form(QFormLayout()); cv.addLayout(form)
            for k in keys:
                _, label, kind, dflt, lo, hi, suf = appctl.CFG_KEYS[k]
                if kind == "bool":
                    w = QCheckBox(T(label)); form.addRow(w)
                elif kind == "int":
                    w = QSpinBox(); w.setRange(lo, hi); w.setSuffix(T(suf)) if suf else None; w.setLayoutDirection(Qt.LeftToRight); form.addRow(T(label), w)
                else:
                    w = QComboBox(); [w.addItem(T(n), v) for v, n in appctl.COUNTER_CHOICES]; form.addRow(T(label), w)
                self.fields[k] = w
            if i == 0:
                note = QLabel(T("إظهار الخروج بإذن والاستراحة لكل دور يتم من جدول الصلاحيات. وحدود الموقع من صفحة «التعاميم والإشعارات»، ووقت الدوام من «الورديات»."))
                note.setWordWrap(True); note.setObjectName("hint"); cv.addWidget(note)
            cv.addStretch(); cg.addWidget(f3, i // 2, i % 2)
        bv.addStretch()
        self.refresh()

    # ------------------------------------------------------------------
    def refresh(self):
        rl = appctl.roles(self.repo)
        for i, (s, _) in enumerate(appctl.SERVICES):
            for j, (r, _) in enumerate(appctl.ROLES):
                self.roles_t.setItem(i, j, _check(s in rl[r]))
        self.roles_t.resizeRowsToContents()
        self.roles_t.setFixedHeight(self.roles_t.horizontalHeader().height() + sum(self.roles_t.rowHeight(i) for i in range(self.roles_t.rowCount())) + 6)
        c = appctl.cfg(self.repo)
        for k, w in self.fields.items():
            if isinstance(w, QCheckBox):
                w.setChecked(bool(c[k]))
            elif isinstance(w, QSpinBox):
                w.setValue(int(c[k]))
            else:
                w.setCurrentIndex(max(0, w.findData(c[k])))
        cur = self.emp.currentData(); self.emp.blockSignals(True); self.emp.clear()
        for e in self.repo.emp_brief():          # 100.39.1: قائمة خفيفة
            self.emp.addItem("%s — %s" % (e["code"], e["name"]), e["id"])
        if cur is not None and self.emp.findData(cur) >= 0:
            self.emp.setCurrentIndex(self.emp.findData(cur))
        self.emp.blockSignals(False); self.load_emp()

    def load_emp(self):
        eid = self.emp.currentData()
        if eid is None:
            self.eff.setText(""); return
        self.role.setCurrentIndex(max(0, self.role.findData(appctl.emp_role(self.repo, eid))))
        o = appctl.overrides(self.repo, eid)
        for k, cb in self.over.items():
            cb.setCurrentIndex(cb.findData("add" if k in o["add"] else "del" if k in o["del"] else "role"))
        eff = appctl.ordered(appctl.allowed(self.repo, eid))
        self.eff.setText(T("يرى الآن: ") + ((", " if get_lang() == "en" else "، ").join(T(appctl.SVC_AR[s]) for s in eff) or T("الدخول والخروج فقط")))

    def collect_roles(self):
        out = {r: [] for r in appctl.ROLE_KEYS}
        for i, (s, _) in enumerate(appctl.SERVICES):
            for j, (r, _) in enumerate(appctl.ROLES):
                it = self.roles_t.item(i, j)
                if it and it.checkState() == Qt.Checked:
                    out[r].append(s)
        return out

    def collect_cfg(self):
        out = {}
        for k, w in self.fields.items():
            out[k] = (1 if w.isChecked() else 0) if isinstance(w, QCheckBox) else w.value() if isinstance(w, QSpinBox) else w.currentData()
        return out

    def save(self):
        if not self.need("automation"):
            return
        appctl.set_roles(self.repo, self.collect_roles()); appctl.set_cfg(self.repo, self.collect_cfg())
        self.log("تعديل صلاحيات وإعدادات تطبيق الموظفين"); self.load_emp()
        say(self, "حُفظت الصلاحيات والإعدادات — تصل للجوالات مع المزامنة التالية")

    def save_emp(self):
        eid = self.emp.currentData()
        if eid is None or not self.need("automation"):
            return
        add = [k for k, cb in self.over.items() if cb.currentData() == "add"]
        rem = [k for k, cb in self.over.items() if cb.currentData() == "del"]
        appctl.set_employee(self.repo, eid, self.role.currentData(), add, rem)
        self.log("صلاحيات تطبيق الموظفين للموظف #%s" % eid); self.load_emp()
        say(self, "حُفظ دور الموظف واستثناءاته")
