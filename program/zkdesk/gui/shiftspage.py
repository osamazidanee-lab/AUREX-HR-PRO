"""الورديات والتناوب — تصميم 10.11.0 (Shifts.dc.html): بطاقة لكل وردية بخط زمني 24 ساعة وشارات السماح والاستراحة
والإضافي والعطلة وعدد موظفيها؛ وبجانبها أنظمة التناوب (مربع لكل يوم من الدورة) والعطل الرسمية القادمة."""
from datetime import date
from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QScrollArea, QFrame, QVBoxLayout, QWidget, QGridLayout
from .. import attendance as A
from . import fonts, uikit
from .pages import HolidaysDialog, Page, PatternsDialog, ShiftDialog, ask, say
from ..i18n import T as _T

TONES = ("#2563EB", "#7C3AED", "#1E293B", "#0D9488", "#D97706", "#DB2777")


def _m(t):
    try:
        h, m = str(t).split(":")[:2]; return int(h) * 60 + int(m)
    except ValueError:
        return 0


class Timeline(QWidget):
    """شريط 00→24 مع مقطع الدوام (يلتف بعد منتصف الليل)."""
    def __init__(self, a, b, color):
        super().__init__(); self.a, self.b, self.color = _m(a), _m(b), QColor(color); self.setFixedHeight(40)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); W = self.width(); pad = 14; w = W - 2 * pad; y = 4; h = 20
        p.setPen(Qt.NoPen); p.setBrush(QColor("#EEF2F7")); p.drawRoundedRect(QRectF(pad, y, w, h), 10, 10)
        x = lambda mins: pad + w * mins / 1440.0              # 00 يساراً و24 يميناً كما بالتصميم
        p.setBrush(self.color)
        if self.b > self.a:
            p.drawRoundedRect(QRectF(x(self.a), y, x(self.b) - x(self.a), h), 10, 10)
        else:                                               # تعبر منتصف الليل: مقطعان
            p.drawRoundedRect(QRectF(x(self.a), y, x(1440) - x(self.a), h), 10, 10)
            p.drawRoundedRect(QRectF(x(0), y, x(self.b) - x(0), h), 10, 10)
        p.setPen(QColor("#94A3B8")); p.setFont(QFont(fonts.family(), 7))
        for hh in (0, 6, 12, 18, 24):
            p.drawText(QRectF(x(hh * 60) - 14, y + h + 2, 28, 12), Qt.AlignCenter, "%02d" % hh)
        p.end()


def chip(text, fg, bg):
    l = QLabel(text); l.setStyleSheet("background:%s;color:%s;border-radius:10px;padding:3px 10px;font-weight:800;font-size:11px" % (bg, fg)); return l


class ShiftsPage(Page):
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الورديات والتناوب", "ساعات الدوام، سماح التأخير، الاستراحة، الإضافي، العطلة الأسبوعية، وأنظمة التناوب")
        self._head.setStyleSheet("QPushButton#herobtn{background:rgba(255,255,255,.16);color:#fff;border:1px solid rgba(255,255,255,.4);border-radius:12px;padding:0 14px;font-weight:800}"
                                 "QPushButton#herobtn2{background:#fff;color:#1D4ED8;border:none;border-radius:12px;padding:0 16px;font-weight:900}")
        for text, fn, name in (("+ وردية جديدة", self.on_add, "herobtn2"), ("+ نظام تناوب", self.on_pat, "herobtn"), ("العطل الرسمية", self.on_hol, "herobtn")):
            b = QPushButton(text); b.setObjectName(name); b.setMinimumHeight(38); b.setProperty("perm", "shifts"); b.clicked.connect(fn); self._head.layout().addWidget(b)
        body = QHBoxLayout(); body.setSpacing(14)
        self.left = QVBoxLayout(); self.left.setSpacing(12); self.right = QVBoxLayout(); self.right.setSpacing(12)
        lw, rw = QWidget(), QWidget(); lw.setLayout(self.left); rw.setLayout(self.right); rw.setFixedWidth(400)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); host = QWidget(); hh = QHBoxLayout(host); hh.setContentsMargins(0, 0, 0, 0)
        hh.addWidget(lw, 1); hh.addWidget(rw); sc.setWidget(host); self.v.addWidget(sc, 1)
        # توافق مع الصفحة القديمة (جدول عام): rows للتصدير
        self.rows = []

    def _clear(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()

    def refresh(self):
        self._clear(self.left); self._clear(self.right)
        shifts = self.repo.shifts(); emps = self.repo.employees(); self.rows = shifts
        n_of = {}
        for e in emps:
            n_of[e.get("shift_id")] = n_of.get(e.get("shift_id"), 0) + 1
        t = QLabel("الورديات (%d)" % len(shifts)); t.setStyleSheet("font-size:16px;font-weight:900;color:#1E3A8A"); self.left.addWidget(t)
        for i, s in enumerate(shifts):
            col = TONES[i % len(TONES)]; card = uikit.panel(margins=(18, 14, 18, 14))
            top = QHBoxLayout(); bar = QFrame(); bar.setFixedSize(6, 40); bar.setStyleSheet("background:%s;border-radius:3px" % col); top.addWidget(bar)
            info = QVBoxLayout(); info.setSpacing(0)
            nm = QLabel(s["name"]); nm.setStyleSheet("font-size:17px;font-weight:900;color:#0B1B3F"); info.addWidget(nm)
            mins = (_m(s["end_t"]) - _m(s["start_t"])) % 1440 or 1440
            night = " · تعبر منتصف الليل" if _m(s["end_t"]) <= _m(s["start_t"]) else ""
            dur = ("%d ساعات" % (mins // 60)) if mins % 60 == 0 else ("%d:%02d ساعة" % (mins // 60, mins % 60))     # 100.32.0: بدل 0.133333
            warn = "  أقل من ساعة: تأكد من الوقت" if mins < 60 else ""
            sub = QLabel("‎%s – %s‎ · %s%s%s" % (s["start_t"], s["end_t"], dur, night, warn))
            sub.setStyleSheet("font-size:12px;color:%s" % ("#B91C1C;font-weight:800" if warn else "#475569")); info.addWidget(sub)
            top.addLayout(info); top.addStretch()
            top.addWidget(chip("%d موظف" % n_of.get(s["id"], 0), "#1D4ED8", "#EEF4FF"))
            ed = QPushButton("تعديل"); ed.setProperty("perm", "shifts"); ed.clicked.connect(lambda _=False, x=s: self.on_edit(x)); top.addWidget(ed)
            de = QPushButton("حذف"); de.setProperty("perm", "shifts"); de.clicked.connect(lambda _=False, x=s: self.on_del(x)); top.addWidget(de)
            card.body.addLayout(top); card.body.addWidget(Timeline(s["start_t"], s["end_t"], col))
            chips = QHBoxLayout(); chips.setSpacing(6)
            wk = "، ".join(A.DAYS_AR[int(k)] for k in str(s.get("weekend") or "").split(",") if k.strip().isdigit()) or "لا يوجد"
            for txt, fg, bg in (("سماح التأخير %s د" % s["grace_min"], "#B45309", "#FFFBEB"), ("استراحة %s د" % s["break_min"], "#047857", "#ECFDF5"),
                                (("الإضافي × %g" % float(s["ot_mult"])) if float(s["ot_mult"] or 0) else "الإضافي: يدوي", "#6D28D9", "#F5F3FF"), ("العطلة: %s" % wk, "#475569", "#F1F5F9")):
                chips.addWidget(chip(txt, fg, bg))
            if not s.get("active", 1):
                chips.addWidget(chip("غير مفعّلة", "#B91C1C", "#FEF2F2"))
            chips.addStretch(); card.body.addLayout(chips); self.left.addWidget(card)
        self.left.addStretch()
        t2 = QLabel("أنظمة التناوب"); t2.setStyleSheet("font-size:16px;font-weight:900;color:#1E3A8A"); self.right.addWidget(t2)
        sid = {s["id"]: (s, TONES[i % len(TONES)]) for i, s in enumerate(shifts)}
        for p_ in self.repo.patterns():
            cnt = sum(1 for e in emps if e.get("pattern_id") == p_["id"])
            card = uikit.panel(p_["name"], "دورة %d أيام · %d موظف" % (len(p_["cyc"]), cnt), margins=(14, 12, 14, 12))
            g = QGridLayout(); g.setSpacing(4)
            for k, x in enumerate(p_["cyc"]):
                s_, col = sid.get(x, (None, "#94A3B8"))
                lbl = QLabel("يوم %d\n%s" % (k + 1, s_["name"] if s_ else "راحة")); lbl.setAlignment(Qt.AlignCenter)
                lbl.setStyleSheet("background:%s;color:%s;border-radius:9px;padding:4px;font-size:10px;font-weight:800" % ((col, "#FFFFFF") if s_ else ("#F1F5F9", "#64748B")))
                g.addWidget(lbl, k // 8, k % 8)
            card.body.addLayout(g); self.right.addWidget(card)
        if not self.repo.patterns():
            e_ = uikit.panel(margins=(14, 12, 14, 12)); l_ = QLabel("لا توجد أنظمة تناوب بعد، اضغط «+ نظام تناوب»."); l_.setStyleSheet("color:#64748B"); e_.body.addWidget(l_); self.right.addWidget(e_)
        hol = uikit.panel("العطل الرسمية القادمة", margins=(14, 12, 14, 12)); hol.title.setStyleSheet("font-size:15px;font-weight:900;color:#3730A3")
        today = date.today().isoformat(); up = [h for h in self.repo.holidays() if str(h["day"]) >= today][:6]
        for h in up:
            r_ = QHBoxLayout(); a = QLabel(h["name"] or "عطلة"); a.setStyleSheet("font-weight:800"); r_.addWidget(a); r_.addStretch()
            try:
                dd = date.fromisoformat(str(h["day"])[:10]); when = "%s %s" % (A.DAYS_AR[dd.weekday()], dd.strftime("%d-%m"))
            except ValueError:
                when = str(h["day"])
            b = QLabel(when); b.setStyleSheet("color:#3730A3;font-weight:800"); r_.addWidget(b); hol.body.addLayout(r_)
        if not up:
            l_ = QLabel("لا توجد عطل قادمة مسجّلة."); l_.setStyleSheet("color:#64748B"); hol.body.addWidget(l_)
        self.right.addWidget(hol); self.right.addStretch()
        self.apply_perms()

    def _save(self, s=None):
        dlg = ShiftDialog(s)
        if dlg.exec() != QDialog.Accepted:
            return
        v = dlg.vals()
        try:
            if s:
                self.repo.update_shift(s["id"], **v)
            else:
                self.repo.add_shift(**v)
        except Exception as e:
            return say(self, "تعذّر الحفظ: %s" % e, True)
        self.log("%s وردية" % ("تعديل" if s else "إضافة")); self.refresh()

    def on_add(self):
        if self.need("shifts"):
            self._save(None)

    def on_edit(self, s):
        if self.need("shifts"):
            self._save(s)

    def on_del(self, s):
        if not self.need("shifts"):
            return
        # 100.51.1: وردية مستعملة بنظام تناوب أو لموظفين: حذفها كان يحوّل أيامهم بصمت لوردية تانية (تأخير/غياب غلط)
        pats = [p["name"] for p in self.repo.patterns() if s["id"] in p.get("cyc", [])]
        emps = [e["name"] for e in self.repo.employees(active_only=False) if e.get("shift_id") == s["id"]]
        if pats or emps:
            parts = []
            if emps:
                parts.append(_T("%d موظف (%s%s)") % (len(emps), "، ".join(emps[:3]), "…" if len(emps) > 3 else ""))
            if pats:
                parts.append(_T("نظام التناوب: %s") % "، ".join(pats[:3]))
            return say(self, _T("لا يمكن حذف الوردية «%s» لأنها مستخدمة لدى: %s.") % (s["name"], _T(" و ").join(parts)) + "\n" + _T("انقلهم إلى وردية أخرى أولاً."), True)
        if ask(self, _T("حذف الوردية «%s»؟") % s["name"]):
            try:
                self.repo.delete_shift(s["id"])
            except Exception as e:
                return say(self, "تعذّر الحذف: %s" % e, True)
            self.log("حذف وردية"); self.refresh()

    def on_pat(self):
        if self.need("shifts"):
            PatternsDialog(self.repo).exec(); self.refresh()

    def on_hol(self):
        if self.need("shifts"):
            HolidaysDialog(self.repo).exec(); self.refresh()
