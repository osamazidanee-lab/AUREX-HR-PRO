# -*- coding: utf-8 -*-
"""100.18.0 — صفحة «الفروع المستقلة»: مكان عمل ثاني داخل الشركة بموظفيه وأجهزته ومستخدميه ورواتبه."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QCheckBox, QComboBox, QDialog, QDoubleSpinBox, QFormLayout, QFrame, QGridLayout, QHBoxLayout, QLabel,
                               QLineEdit, QListWidget, QListWidgetItem, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .. import workunits
from ..i18n import T
from .pages import Page, ask, dialog_header, icon_btn, rtl_form, say
from .syscenter import _chip


def _checklist(items, chosen):
    lw = QListWidget(); lw.setMinimumHeight(130)
    for iid, name in items:
        it = QListWidgetItem(name); it.setData(Qt.UserRole, iid); it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
        it.setCheckState(Qt.Checked if iid in chosen else Qt.Unchecked); lw.addItem(it)
    return lw


def _checked(lw):
    return [lw.item(i).data(Qt.UserRole) for i in range(lw.count()) if lw.item(i).checkState() == Qt.Checked]


class UnitDialog(QDialog):
    def __init__(self, repo, unit=None, parent=None):
        super().__init__(parent); self.repo = repo; self.unit = unit or {}
        self.setWindowTitle(T("فرع مستقل")); self.setMinimumWidth(620)
        v = QVBoxLayout(self)
        v.addWidget(dialog_header("فرع مستقل" if not unit else "تعديل الفرع", "customers", "#0EA5E9", "#1D4ED8",
                                  "موظفو الفرع وأجهزته وطرق البصمة — ومستخدموه لا يرون إلا بياناته"))
        f = rtl_form(QFormLayout())
        self.name = QLineEdit(self.unit.get("name", "")); self.name.setPlaceholderText(T("مثال: فرع المنطقة الصناعية"))
        f.addRow(T("اسم الفرع"), self.name); v.addLayout(f)
        g = QGridLayout()
        g.addWidget(QLabel(T("أقسام موظفي الفرع")), 0, 0); g.addWidget(QLabel(T("أجهزة البصمة الخاصة بالفرع")), 0, 1)
        self.depts = _checklist([(d["id"], d["name_ar"]) for d in repo.departments()], self.unit.get("depts", []))
        self.devs = _checklist([(d["id"], "%s  (%s)" % (d.get("name") or "", d.get("ip") or "")) for d in repo.db.q("SELECT * FROM devices ORDER BY name")],
                               self.unit.get("devices", []))
        g.addWidget(self.depts, 1, 0); g.addWidget(self.devs, 1, 1); v.addLayout(g)
        pb = QFrame(); pb.setObjectName("card"); pv = QVBoxLayout(pb)
        pv.addWidget(QLabel(T("طرق البصمة المسموحة لموظفي الفرع")))
        r = QHBoxLayout()
        self.dev_p = QCheckBox(T("جهاز البصمة")); self.dev_p.setChecked(self.unit.get("device_punch", True))
        self.mob_p = QCheckBox(T("بصمة الجوال (تطبيق الموظف)")); self.mob_p.setChecked(self.unit.get("mobile_punch", True))
        r.addWidget(self.dev_p); r.addWidget(self.mob_p); r.addStretch(); pv.addLayout(r)
        geo = self.unit.get("geo") or {}
        self.geo_on = QCheckBox(T("نطاق موقع خاص بالفرع لبصمة الجوال")); self.geo_on.setChecked(bool(geo)); pv.addWidget(self.geo_on)
        gr = QHBoxLayout()
        self.lat, self.lon, self.rad = QDoubleSpinBox(), QDoubleSpinBox(), QDoubleSpinBox()
        for w, lo, hi, dec, val in ((self.lat, -90, 90, 6, geo.get("lat", 0)), (self.lon, -180, 180, 6, geo.get("lon", 0)), (self.rad, 20, 5000, 0, geo.get("radius", 150))):
            w.setRange(lo, hi); w.setDecimals(dec); w.setValue(val)
        for lbl, w in (("خط العرض", self.lat), ("خط الطول", self.lon), ("نصف القطر (م)", self.rad)):
            gr.addWidget(QLabel(T(lbl))); gr.addWidget(w)
        pv.addLayout(gr); v.addWidget(pb)
        self.err = QLabel(""); self.err.setStyleSheet("color:#B91C1C;font-weight:700"); self.err.setWordWrap(True); v.addWidget(self.err)
        r = QHBoxLayout(); ok = QPushButton(T("حفظ الفرع")); ok.setObjectName("primary"); no = QPushButton(T("إلغاء"))
        ok.clicked.connect(self.save); no.clicked.connect(self.reject); r.addStretch(); r.addWidget(no); r.addWidget(ok); v.addLayout(r)

    def save(self):
        u = {"id": self.unit.get("id", 0), "name": self.name.text(), "depts": _checked(self.depts), "devices": _checked(self.devs),
             "device_punch": self.dev_p.isChecked(), "mobile_punch": self.mob_p.isChecked(),
             "geo": {"lat": self.lat.value(), "lon": self.lon.value(), "radius": self.rad.value()} if self.geo_on.isChecked() else None}
        if not u["device_punch"] and not u["mobile_punch"]:
            return self.err.setText(T("اختر طريقة بصمة واحدة على الأقل"))
        try:
            self.saved = workunits.upsert(self.repo, u)
        except ValueError as e:
            return self.err.setText(T(str(e)))
        self.accept()


class UnitUserDialog(QDialog):
    def __init__(self, repo, unit, parent=None):
        super().__init__(parent); self.repo, self.unit = repo, unit
        self.setWindowTitle(T("مستخدم للفرع")); self.setMinimumWidth(480)
        v = QVBoxLayout(self)
        v.addWidget(dialog_header(T("مستخدم لفرع «%s»") % unit["name"], "key", "#059669", "#0EA5E9", "يدخل باسم مستخدم وكلمة سر ولا يرى إلا موظفي الفرع"))
        f = rtl_form(QFormLayout())
        self.u, self.fn, self.p1, self.p2 = QLineEdit(), QLineEdit(), QLineEdit(), QLineEdit()
        self.u.setLayoutDirection(Qt.LeftToRight); self.u.setPlaceholderText("branch2.manager")
        for p in (self.p1, self.p2):
            p.setEchoMode(QLineEdit.Password)
        self.role = QComboBox()
        for k, (title, _) in workunits.UNIT_ROLES.items():
            self.role.addItem(T(title), k)
        for lbl, w in (("اسم المستخدم (إنجليزي)", self.u), ("الاسم الكامل", self.fn), ("كلمة السر", self.p1), ("تأكيد كلمة السر", self.p2), ("الصلاحيات", self.role)):
            f.addRow(T(lbl), w)
        v.addLayout(f)
        h = QLabel(T("تقدر تعدّل صلاحياته بالتفصيل لاحقاً من «المستخدمون والصلاحيات».")); h.setObjectName("hint"); h.setWordWrap(True); v.addWidget(h)
        self.err = QLabel(""); self.err.setStyleSheet("color:#B91C1C;font-weight:700"); self.err.setWordWrap(True); v.addWidget(self.err)
        r = QHBoxLayout(); ok = QPushButton(T("إنشاء المستخدم")); ok.setObjectName("primary"); no = QPushButton(T("إلغاء"))
        ok.clicked.connect(self.save); no.clicked.connect(self.reject); r.addStretch(); r.addWidget(no); r.addWidget(ok); v.addLayout(r)

    def save(self):
        if self.p1.text() != self.p2.text():
            return self.err.setText(T("كلمتا السر غير متطابقتين"))
        from .. import perms                                       # 100.29.2: لا يمنح غير المدير صلاحيات لا يملكها
        keys = workunits.UNIT_ROLES.get(self.role.currentData(), ("", []))[1]
        bad = perms.manage_error(getattr(self.parent().window() if self.parent() else None, "user", None), None, set(keys))
        if bad:
            return self.err.setText(T(bad))
        try:
            workunits.add_unit_user(self.repo, self.unit, self.u.text(), self.fn.text(), self.p1.text(), self.role.currentData())
        except (ValueError, KeyError) as e:
            return self.err.setText(T(str(e)))
        self.accept()


class UnitsPage(Page):
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "الفروع المستقلة", "مكان عمل ثاني داخل الشركة: موظفوه، أجهزته، طرق البصمة، ومستخدمون يديرون رواتبه وحقوقه فقط")
        self.win = win
        r = QHBoxLayout()
        r.addWidget(icon_btn("فرع مستقل جديد", self.add, "customers", "", "", perm="users", primary=True))
        r.addStretch(); self.v.addLayout(r)
        hint = QLabel(T("كيف يعمل: اختر أقسام موظفي الفرع وأجهزته ← أنشئ له مستخدماً ← يدخل المستخدم من أي جهاز متصل بالسيرفر فلا يرى إلا موظفي فرعه: "
                        "الحضور، الإجازات، السلف، المكافآت والخصومات، والرواتب.")); hint.setObjectName("hint"); hint.setWordWrap(True); self.v.addWidget(hint)
        self.area = QScrollArea(); self.area.setWidgetResizable(True); self.area.setFrameShape(QFrame.NoFrame)
        self.box = QWidget(); self.grid = QGridLayout(self.box); self.grid.setSpacing(14); self.grid.setAlignment(Qt.AlignTop)
        self.area.setWidget(self.box); self.v.addWidget(self.area, 1)

    def refresh(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.deleteLater()
        units = workunits.load(self.repo)
        emps, devs = self.repo.employees_unscoped(True), self.repo.db.q("SELECT * FROM devices ORDER BY name")
        depts = {d["id"]: d["name_ar"] for d in self.repo.departments()}
        if not units:
            e = QLabel(T("لا توجد فروع مستقلة بعد — اضغط «فرع مستقل جديد».")); e.setObjectName("hint"); e.setAlignment(Qt.AlignCenter)
            self.grid.addWidget(e, 0, 0); return
        for i, u in enumerate(units):
            self.grid.addWidget(self._card(u, workunits.summary(self.repo, u, emps, devs), depts), i // 2, i % 2)

    def _card(self, u, sm, depts):
        f = QFrame(); f.setObjectName("card"); f.setMinimumHeight(220)
        f.setStyleSheet("QFrame#card{background:#FFFFFF;border:1px solid #E2E8F0;border-radius:18px;border-top:5px solid #0EA5E9}")
        v = QVBoxLayout(f); v.setContentsMargins(18, 14, 18, 14)
        h = QHBoxLayout(); t = QLabel("🏢  " + u["name"]); t.setStyleSheet("font-size:17px;font-weight:900;color:#0B1B3F"); h.addWidget(t); h.addStretch()
        for on, txt in ((u["device_punch"], "جهاز البصمة"), (u["mobile_punch"], "بصمة الجوال")):
            if on:
                h.addWidget(_chip("✔ " + txt, "#047857", "#DCFCE7"))
        v.addLayout(h)
        k = QHBoxLayout()
        for val, lbl in ((sm["employees"], "موظف"), (len(sm["devices"]), "جهاز بصمة"), (sm["users"], "مستخدم")):
            b = QLabel("<b style='font-size:22px'>%d</b><br>%s" % (val, T(lbl))); b.setAlignment(Qt.AlignCenter)
            b.setStyleSheet("background:#F1F5F9;border-radius:12px;padding:6px 14px;color:#0F172A"); k.addWidget(b)
        v.addLayout(k)
        info = QLabel(T("الأقسام: ") + ("، ".join(depts.get(d, "?") for d in u["depts"]) or "—") + "<br>" + T("الأجهزة: ") + ("، ".join(sm["devices"]) or "—")
                      + ("<br>" + T("نطاق موقع خاص: %d م") % u["geo"]["radius"] if u["geo"] else ""))
        info.setWordWrap(True); info.setStyleSheet("color:#475569;font-size:12px"); v.addWidget(info)
        users = workunits.unit_users(self.repo, u)
        if users:
            ul = QLabel(T("المستخدمون: ") + "، ".join("%s (%s)" % (x["username"], x.get("full_name") or "") for x in users))
            ul.setWordWrap(True); ul.setStyleSheet("color:#1D4ED8;font-size:12px;font-weight:700"); v.addWidget(ul)
        r = QHBoxLayout()
        r.addWidget(icon_btn("إضافة مستخدم", lambda uu=u: self.add_user(uu), "key", "", "", perm="users", primary=True))
        r.addWidget(icon_btn("تعديل", lambda uu=u: self.edit(uu), "settings", "", "", perm="users"))
        r.addWidget(icon_btn("حذف الفرع", lambda uu=u: self.delete(uu), "shield", "", "", perm="users"))
        r.addStretch(); v.addLayout(r)
        return f

    def add(self):
        if self.need("users") and UnitDialog(self.repo, None, self).exec() == QDialog.Accepted:
            self.log("فرع مستقل جديد"); self.refresh()

    def edit(self, u):
        if self.need("users") and UnitDialog(self.repo, u, self).exec() == QDialog.Accepted:
            self.log("تعديل فرع %s" % u["name"]); self.refresh()

    def add_user(self, u):
        if self.need("users") and UnitUserDialog(self.repo, u, self).exec() == QDialog.Accepted:
            self.refresh(); say(self, "تم إنشاء المستخدم — يدخل باسمه وكلمة سره من أي جهاز متصل بالسيرفر.", False, "الفروع المستقلة")

    def delete(self, u):
        if self.need("users") and ask(self, "حذف فرع «%s»؟ الموظفون والبيانات لا تُحذف — فقط يُلغى تقسيم الفرع." % u["name"]):
            workunits.remove(self.repo, u["id"]); self.log("حذف فرع %s" % u["name"]); self.refresh()
