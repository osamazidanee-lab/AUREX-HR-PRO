"""100.41.0 — «بطاقة الموظف» من لوحة «المداومون الآن» (التصميم 13 المعتمد): كبسة على أي اسم بأي طريقة عرض.

رأس كحلي (الحرفان، الاسم الرباعي، الرقم · القسم · الوظيفة، الحالة الآن)، وأربع بطاقات: دوام اليوم، البيانات الشخصية،
هالشهر، الإجازات والسلف — وتحتها: فتح ملف الموظف، بصماته اليوم، تقرير الشهر، تعديل (حسب الصلاحية).
البيانات تُقرأ بخيط خلفي (dutyinfo.employee_info) فالنافذة تفتح فوراً بلا تعليق."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QColor, QIcon
from PySide6.QtWidgets import QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..i18n import T
from . import design2, theme
from .deptduty import initials, status


def _dark():
    return bool(getattr(theme, "DARK", False))


def _hm(sec):
    sec = int(sec or 0)
    return "%d:%02d" % (sec // 3600, sec % 3600 // 60)


def _qss():
    dk = _dark()
    bg, card, line, ink, mut = ("#0F172A", "#111827", "#1F2937", "#F1F5F9", "#94A3B8") if dk else ("#FFFFFF", "#FFFFFF", "#ECE7DA", "#141B3A", "#6B7280")
    return ("QDialog#dutydlg{background:%(bg)s}"
            "QFrame#ddhead{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #1A2A66,stop:1 #0B1430);border-radius:0}"
            "QFrame#ddhead QLabel{background:transparent}"
            "QLabel#ddname{color:#FFFFFF;font-size:22px;font-weight:900}QLabel#ddsub{color:#C9D3EE;font-size:13px;font-weight:700}"
            "QFrame#ddhead QLabel#ddav{border-radius:30px;background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #FFF4D6,stop:1 #F3D38B);color:#0B1430;font-size:20px;font-weight:900}"
            "QPushButton#ddx{background:rgba(255,255,255,20);color:#FFFFFF;border:none;border-radius:12px;min-width:36px;max-width:36px;min-height:36px;max-height:36px}"
            "QPushButton#ddx:hover{background:rgba(255,255,255,40)}"
            "QFrame#ddcard{background:%(card)s;border:1px solid %(line)s;border-radius:16px}"
            "QFrame#ddcard QLabel{background:transparent}"
            "QLabel#ddsec{color:%(gold)s;font-size:14.5px;font-weight:900}"
            "QLabel#ddk{color:%(mut)s;font-size:12.5px;font-weight:700}QLabel#ddv{color:%(ink)s;font-size:13.5px;font-weight:900}"
            "QFrame#ddline{background:%(line)s;max-height:1px;min-height:1px}"
            "QPushButton#ddbtn{background:transparent;color:%(ink)s;border:1.5px solid #D9B762;border-radius:12px;padding:9px 14px;font-size:13.5px;font-weight:900}"
            "QPushButton#ddbtn:hover{background:rgba(233,196,106,40)}QPushButton#ddbtn:disabled{color:#94A3B8;border-color:%(line)s}"
            "QPushButton#ddmain{background:#141B3A;color:#F3D98B;border:none;border-radius:12px;padding:9px 14px;font-size:13.5px;font-weight:900}"
            "QPushButton#ddmain:disabled{background:#475569;color:#CBD5E1}"
            "QLabel#ddchip{border-radius:9px;padding:2px 9px;font-size:12px;font-weight:900}") % {"bg": bg, "card": card, "line": line, "ink": ink, "mut": mut, "gold": "#E9C46A" if dk else "#8A5A06"}


class _Card(QFrame):
    def __init__(self, icon, title):
        super().__init__(); self.setObjectName("ddcard"); self.setProperty("royal_fixed", True)
        v = self.v = QVBoxLayout(self); v.setContentsMargins(16, 12, 16, 12); v.setSpacing(4)
        h = QHBoxLayout(); h.setSpacing(8); ic = QLabel(); ic.setPixmap(design2.pix(icon, 18, "#A1700F", 2.0)); h.addWidget(ic)
        t = QLabel(T(title)); t.setObjectName("ddsec"); h.addWidget(t); h.addStretch(); v.addLayout(h)
        self.rows = QVBoxLayout(); self.rows.setSpacing(2); v.addLayout(self.rows); v.addStretch()

    def row(self, key, val, color=None):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 3, 0, 3); h.setSpacing(10)
        k = QLabel(T(key)); k.setObjectName("ddk"); h.addWidget(k)
        v = QLabel(str(val)); v.setObjectName("ddv"); v.setTextInteractionFlags(Qt.TextSelectableByMouse); v.setWordWrap(True)
        # 100.41.0 فحص الواجهة: محاذاة ثابتة لآخر السطر — القيم العربية بالواجهة الإنجليزية (والعكس) كانت تلزق بالعنوان
        from PySide6.QtWidgets import QApplication
        v.setAlignment(Qt.AlignAbsolute | Qt.AlignVCenter | (Qt.AlignLeft if QApplication.layoutDirection() == Qt.RightToLeft else Qt.AlignRight))
        if color:
            v.setStyleSheet("color:%s" % color)
        h.addWidget(v, 1); self.rows.addWidget(w)
        ln = QFrame(); ln.setObjectName("ddline"); self.rows.addWidget(ln)
        return v

    def chips(self, items):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 6, 0, 0); h.setSpacing(6)
        for text, fg, bg in items[:8]:
            c = QLabel(text); c.setObjectName("ddchip"); c.setStyleSheet("color:%s;background:%s" % (fg, bg)); h.addWidget(c)
        h.addStretch(); self.rows.addWidget(w)


class EmpDutyDialog(QDialog):
    """action(key): file / punches / month / edit — النافذة الرئيسية تنفّذها (بصلاحياتها)."""
    action = Signal(str)

    def __init__(self, parent, repo, item, can=lambda k: True):
        super().__init__(parent); self.repo, self.item, self.can = repo, dict(item or {}), can; self.info = None
        self.setObjectName("dutydlg"); self.setProperty("royal_fixed", True); self.setStyleSheet(_qss()); self.setWindowTitle(T("بيانات الموظف"))
        self.setModal(True)
        from .pages import fit_window
        fit_window(self, 940, 640, margin=24, min_w=0, min_h=0)
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(0)
        # ---- الرأس
        hd = QFrame(); hd.setObjectName("ddhead"); hh = QHBoxLayout(hd); hh.setContentsMargins(22, 16, 22, 16); hh.setSpacing(14)
        av = QLabel(initials(self.item.get("name"))); av.setObjectName("ddav"); av.setFixedSize(60, 60); av.setAlignment(Qt.AlignCenter); hh.addWidget(av)
        tv = QVBoxLayout(); tv.setSpacing(2)
        self.l_name = QLabel(str(self.item.get("name") or "")); self.l_name.setObjectName("ddname"); self.l_name.setTextInteractionFlags(Qt.TextSelectableByMouse)
        self.l_sub = QLabel(self._sub()); self.l_sub.setObjectName("ddsub"); self.l_sub.setWordWrap(True)
        tv.addWidget(self.l_name); tv.addWidget(self.l_sub); hh.addLayout(tv, 1)
        st, sc = status(self.item) if self.item else (T("لم يبصم"), "#EF4444")
        if self.item.get("state") == "in":
            st = T("مداوم الآن")
        c = QColor(sc)
        # 100.43.0: النص بلون الحالة بس أفتح (الرأس كحلي غامق — الأحمر الصافي كان صعب ينقرا: تباين 3.4)
        tc = QColor(int(c.red() + (255 - c.red()) * .45), int(c.green() + (255 - c.green()) * .45), int(c.blue() + (255 - c.blue()) * .45)).name()
        pill = QLabel("● " + st); pill.setStyleSheet("color:%s;background:rgba(%d,%d,%d,46);border:1px solid rgba(%d,%d,%d,110);border-radius:13px;padding:4px 12px;font-size:13px;font-weight:900"
                                                    % (tc, c.red(), c.green(), c.blue(), c.red(), c.green(), c.blue()))
        hh.addWidget(pill)
        x = QPushButton(); x.setObjectName("ddx"); x.setIcon(QIcon(design2.pix("x", 16, "#FFFFFF", 2.2)))
        x.setCursor(Qt.PointingHandCursor); x.setToolTip(T("إغلاق")); x.clicked.connect(self.reject); hh.addWidget(x)
        root.addWidget(hd)
        # ---- البطاقات
        body = QWidget(); bv = QVBoxLayout(body); bv.setContentsMargins(20, 16, 20, 16); bv.setSpacing(12)
        self.grid = QGridLayout(); self.grid.setSpacing(12); bv.addLayout(self.grid, 1)
        self.wait = QLabel(T("جارٍ تحميل البيانات…")); self.wait.setAlignment(Qt.AlignCenter); self.wait.setObjectName("ddk"); self.grid.addWidget(self.wait, 0, 0)
        # ---- الأزرار
        bh = QHBoxLayout(); bh.setSpacing(10); self.btns = {}
        for key, text, ic, perm, main in (("file", "فتح ملف الموظف", "users", "employees", True), ("punches", "بصماته اليوم", "finger", "reports", False),
                                          ("month", "تقرير الشهر", "report", "reports", False), ("edit", "تعديل", "settings", "employees.edit", False)):
            b = QPushButton(T(text)); b.setObjectName("ddmain" if main else "ddbtn"); b.setCursor(Qt.PointingHandCursor)
            b.setIcon(QIcon(design2.pix(ic, 16, "#F3D98B" if main else ("#E9C46A" if _dark() else "#141B3A"), 2.0)))
            ok = bool(can(perm)); b.setEnabled(ok)
            if not ok:
                b.setToolTip(T("ليس لديك صلاحية لهذا"))
            b.clicked.connect(lambda _=False, k=key: self._act(k)); bh.addWidget(b, 1); self.btns[key] = b
        bv.addLayout(bh); root.addWidget(body, 1)
        self.load()

    def _sub(self, info=None):
        i = info or self.item
        parts = [T("رقم الموظف %s") % (i.get("code") or "—"), (T("قسم %s") % i.get("dept")) if i.get("dept") else ""]
        if info and info.get("job"):
            parts.append(info["job"])
        return " · ".join(x for x in parts if x)

    def _act(self, key):
        self.action.emit(key); self.accept()

    def load(self):
        from .. import dutyinfo
        from .pages import run_bg
        eid, item, can, repo = self.item.get("id"), self.item, self.can, self.repo
        run_bg(self, lambda: dutyinfo.employee_info(repo, eid, item, can), self._loaded)

    def _loaded(self, info, err):
        try:
            self.wait.hide()
        except RuntimeError:
            return
        if err or not info:
            self.wait.setText(T("تعذّر تحميل بيانات الموظف")); self.wait.show(); return
        self.info = info; self.l_name.setText(info["name"]); self.l_sub.setText(self._sub(info))
        dk = _dark(); green = "#4ADE80" if dk else "#15803D"; amber = "#FBBF24" if dk else "#B45309"
        # دوام اليوم
        c1 = _Card("clockin", "دوام اليوم")
        sh = info.get("shift") or "—"
        c1.row("الوردية", T(sh) if sh == "راحة اليوم" else sh)
        f, l_ = info.get("first"), info.get("last")
        dev = lambda x: ("%s · %s" % (x["ts"], T(x["dev"]))) if x.get("dev") else x["ts"]     # noqa: E731
        c1.row("أول بصمة", dev(f) if f else T("لم يبصم اليوم"))
        c1.row("آخر بصمة", dev(l_) if l_ else "—")
        c1.row("ساعات حتى الآن", _hm(info.get("hours_sec")))
        late = info.get("late") or 0
        c1.row("تأخير اليوم", (T("%d د") % late) if late else T("لا يوجد"), amber if late else green)
        if info.get("punches"):
            dk = _dark()
            cin = ("#4ADE80", "#14352A") if dk else ("#047857", "#ECFDF5")
            cout = ("#FDBA74", "#3A2414") if dk else ("#C2410C", "#FFF7ED")
            c1.chips([(("↓ " if p_["kind"] == "in" else "↑ ") + p_["ts"],) + (cin if p_["kind"] == "in" else cout)
                      for p_ in info["punches"]])
        # البيانات الشخصية
        c2 = _Card("users", "البيانات الشخصية")
        c2.row("الاسم الكامل", info["name"])
        if info.get("phone") is not None:
            c2.row("الجوال", info["phone"] or "—")
        if info.get("hire") is not None:
            c2.row("تاريخ التعيين", info["hire"] or "—")
        if info.get("manager") is not None:
            c2.row("المدير المباشر", info["manager"] or "—")
        if info.get("methods") is not None:
            c2.row("طريقة البصمة", " · ".join(T(m) for m in info["methods"]) or "—")
        if all(info.get(k) is None for k in ("phone", "hire", "manager", "methods")):
            c2.row("ملاحظة", T("ليس لديك صلاحية رؤية البيانات الشخصية"))
        # هالشهر
        c3 = _Card("cal", "هذا الشهر"); m = info.get("month")
        if m is not None:
            c3.row("أيام الحضور", T("%d من %d") % (m["present"], m["work_days"]))
            c3.row("مرات التأخير", ("%d (%s)" % (m["late_days"], T("%d د") % m["late_min"])) if m["late_days"] else "0")
        if info.get("ot_hours") is not None:
            c3.row("إضافي معتمد", T("%s س") % ("%g" % info["ot_hours"]))
        it = info.get("item") or {}
        if it.get("limit"):
            c3.row("ساعات الشهر", "%s / %s" % (_hm(float(it.get("month_hours") or 0) * 3600), _hm(float(it["limit"]) * 3600)))
        if m is None and info.get("ot_hours") is None:
            c3.row("ملاحظة", T("ليس لديك صلاحية التقارير"))
        # الإجازات والسلف
        c4 = _Card("wallet", "الإجازات والسلف")
        if info.get("leave_left") is not None:
            c4.row("رصيد الإجازة السنوية", T("%s أيام") % ("%g" % float(info["leave_left"])))
        if info.get("pending") is not None:
            pend = [T(fmt) % tuple(T(str(a)) for a in args) if args else T(fmt) for fmt, args in info["pending"]]
            c4.row("طلبات معلّقة", "، ".join(pend) if pend else T("لا يوجد"), amber if pend else None)
        if info.get("loan_left") is not None:
            ll = info["loan_left"]
            c4.row("سلفة مفتوحة", (T("باقي %s") % (ll if isinstance(ll, str) else "%g" % ll)) if ll else T("لا يوجد"))
        if all(info.get(k) is None for k in ("leave_left", "pending", "loan_left")):
            c4.row("ملاحظة", T("ليس لديك صلاحية الإجازات والسلف"))
        for n, c in enumerate((c1, c2, c3, c4)):
            self.grid.addWidget(c, n // 2, n % 2)
        for k in range(2):
            self.grid.setColumnStretch(k, 1)


def open_for(win, repo, item, can):
    """يفتح البطاقة ويرجع الحوار (للاختبارات). الأزرار تنادي win.duty_action(key, item)."""
    d = EmpDutyDialog(win, repo, item, can)
    d.action.connect(lambda k: getattr(win, "duty_action", lambda *_: None)(k, item))
    return d
