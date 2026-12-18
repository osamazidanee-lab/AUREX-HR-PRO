"""100.41.0 — الإعدادات ← الشاشة الرئيسية ← «المداومون الآن — طريقة العرض» (التصميم 14 المعتمد).

خمس طرق عرض (الحالية 100.40.0 هي الافتراضية وتبقى كما هي)، وأربع مجموعات خيارات: الأقسام، الأسماء والبطاقات،
الحركة والتحديث، شو يطلع. كل تغيير يتطبّق فوراً على الشاشة الرئيسية ويتحفظ لي أنا أو (للمدير) لكل المستخدمين."""
import copy

from PySide6.QtCore import QRectF, Qt, Signal
from PySide6.QtGui import QColor, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton, QSizePolicy, QToolButton,
                               QVBoxLayout, QWidget)

from .. import uiprefs
from ..i18n import T
from . import design2, theme
from .empui import Switch

PERIODS = ((0, "بدون تقليب"), (4, "4 ثواني"), (6, "6 ثواني"), (10, "10 ثواني"), (15, "15 ثانية"), (30, "30 ثانية"))
OPTS = {"empty": (("grey", "تظهر رمادية"), ("hide", "تختفي")),
        "order": (("total", "الأكثر موظفين أول"), ("now", "الأكثر مداومين أول"), ("name", "حسب الاسم"), ("low", "الأقل تغطية أول")),
        "name": (("short", "الاسم + العائلة"), ("full", "الاسم الكامل"), ("first", "الاسم الأول")),
        "under": (("status", "الحالة"), ("in", "وقت الدخول"), ("dept", "القسم"), ("code", "رقم الموظف"), ("none", "ولا شي")),
        "avatar": (("initials", "الحرفين"), ("photo", "صورة الموظف")),
        "size": (("S", "صغير"), ("M", "متوسط"), ("L", "كبير")),
        "sort": (("hours", "الأطول دواماً أول"), ("in", "حسب وقت الدخول"), ("name", "حسب الاسم"), ("status", "حسب الحالة"), ("late", "الأكثر تأخيراً أول")),
        "left": (("dim", "يظهروا باهتين"), ("normal", "عادي"), ("hide", "ما يظهروا")),
        "click": (("details", "بيانات الموظف كاملة"), ("file", "ملف الموظف"), ("board", "لوحة الدوام المباشرة"))}


def _dark():
    return bool(getattr(theme, "DARK", False))


def _qss():
    dk = _dark()
    bg, line, ink, mut = ("#111827", "#1F2937", "#F1F5F9", "#A7B1C2") if dk else ("#FFFFFF", "#EEE8DA", "#141B3A", "#565E6C")
    return ("QFrame#dsbox{background:%(bg)s;border:1px solid %(line)s;border-radius:18px}QFrame#dsbox QLabel{background:transparent}"
            "QLabel#dsh{color:%(gold)s;font-size:15.5px;font-weight:900}QLabel#dsk{color:%(ink)s;font-size:13px;font-weight:700}"
            "QLabel#dstitle{color:%(ink)s;font-size:22px;font-weight:900;background:transparent}"
            "QLabel#dssub{color:%(mut)s;font-size:13px;font-weight:600;background:transparent}"
            "QFrame#dsline{background:%(line)s;max-height:1px;min-height:1px}"
            "QPushButton#dsseg{background:%(bg)s;color:%(ink)s;border:1.5px solid %(line)s;border-radius:11px;padding:5px 12px;font-weight:800;font-size:12.5px}"
            "QPushButton#dsseg:checked{background:#141B3A;color:#F3D98B;border-color:#141B3A}QPushButton#dsseg:disabled{color:#94A3B8}"
            "QComboBox,QToolButton#dsdepts{background:%(bg)s;color:%(ink)s;border:1.5px solid %(line)s;border-radius:11px;padding:4px 10px;font-weight:800;font-size:12.5px;min-height:24px}"
            "QPushButton#dsbtn{background:%(bg)s;color:%(ink)s;border:1.5px solid %(line)s;border-radius:12px;padding:8px 18px;font-weight:900;font-size:13.5px}"
            "QPushButton#dsbtn:hover{border-color:#C99A2E}"
            "QLabel#dsnote{color:#B45309;font-weight:800;background:transparent}") % {"bg": bg, "line": line, "ink": ink, "mut": mut, "gold": "#E9C46A" if dk else "#8A5A06"}


class ModeCard(QFrame):
    """بطاقة طريقة عرض: معاينة صغيرة مرسومة + الاسم + الشرح، وإطار ذهبي وعلامة ✓ للمختارة."""
    picked = Signal(str)

    def __init__(self, key, title, desc, current=False):
        super().__init__(); self.key, self.title, self.desc, self.sel, self.current = key, T(title), T(desc), False, current
        self.setCursor(Qt.PointingHandCursor); self.setMinimumSize(150, 196); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        self.setFixedHeight(196); self.setProperty("royal_fixed", True)

    def set_sel(self, on):
        self.sel = bool(on); self.update()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.isEnabled():
            self.picked.emit(self.key)

    def paintEvent(self, _):
        from . import fonts
        from PySide6.QtGui import QFont
        dk = _dark(); p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(2, 2, -2, -2)
        rtl = self.layoutDirection() == Qt.RightToLeft
        path = QPainterPath(); path.addRoundedRect(r, 16, 16); p.fillPath(path, QColor("#111827" if dk else "#FFFFFF"))
        p.setPen(QPen(QColor("#D4AF37") if self.sel else QColor("#1F2937" if dk else "#ECE7DA"), 2.4 if self.sel else 1.2)); p.setBrush(Qt.NoBrush); p.drawPath(path)
        pv = QRectF(r.x() + 10, r.y() + 10, r.width() - 20, 84); pp = QPainterPath(); pp.addRoundedRect(pv, 10, 10); p.fillPath(pp, QColor("#0F1B45"))
        self._preview(p, pv.adjusted(8, 8, -8, -8))
        if self.current or self.key != "classic":
            f = QFont(fonts.family()); f.setPixelSize(10); f.setBold(True); p.setFont(f)
            tag = T("الحالي") if self.key == "classic" else T("جديد"); tw = p.fontMetrics().horizontalAdvance(tag) + 14
            tr = QRectF(pv.right() - tw - 4 if rtl else pv.left() + 4, pv.top() + 4, tw, 17)
            p.setPen(Qt.NoPen); p.setBrush(QColor("#F3D98B")); p.drawRoundedRect(tr, 8, 8); p.setPen(QColor("#0B1430")); p.drawText(tr, Qt.AlignCenter, tag)
        al = (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignTop
        f = QFont(fonts.family()); f.setPixelSize(13); f.setBold(True); p.setFont(f); p.setPen(QColor("#F1F5F9" if dk else "#141B3A"))
        p.drawText(QRectF(r.x() + 12, pv.bottom() + 8, r.width() - 24, 22), al | Qt.AlignVCenter, p.fontMetrics().elidedText(self.title, Qt.ElideRight, int(r.width() - 24)))
        f.setPixelSize(11); f.setBold(False); p.setFont(f); p.setPen(QColor("#94A3B8" if dk else "#6B7280"))
        p.drawText(QRectF(r.x() + 12, pv.bottom() + 32, r.width() - 24, r.bottom() - pv.bottom() - 36), al | Qt.TextWordWrap, self.desc)
        if self.sel:
            c = QRectF(r.right() - 26 if not rtl else r.x() + 4, r.y() - 0, 22, 22)
            p.setPen(Qt.NoPen); p.setBrush(QColor("#D4AF37")); p.drawEllipse(c)
            p.drawPixmap(c.adjusted(5, 5, -5, -5).toRect(), design2.pix("check", 12, "#FFFFFF", 2.6))
        p.end()

    def _preview(self, p, r):
        tile, gold, green, grey = QColor("#26346A"), QColor("#E9C46A"), QColor("#22C55E"), QColor("#475569")
        p.setPen(Qt.NoPen)
        if self.key == "classic":
            for k in range(8):
                rr, cc = divmod(k, 4); w = (r.width() - 18) / 4; h = (r.height() - 6) / 2
                p.setBrush(tile); p.drawRoundedRect(QRectF(r.x() + cc * (w + 6), r.y() + rr * (h + 6), w, h), 4, 4)
        elif self.key == "scroll":
            y = r.y()
            for _ in range(2):
                p.setBrush(gold); p.drawRoundedRect(QRectF(r.x(), y, r.width(), 6), 3, 3); y += 10
                w = (r.width() - 18) / 4
                for c in range(4):
                    p.setBrush(tile); p.drawRoundedRect(QRectF(r.x() + c * (w + 6), y, w, 16), 3, 3)
                y += 22
        elif self.key == "tiles":
            for k in range(6):
                rr, cc = divmod(k, 3); w = (r.width() - 12) / 3; h = (r.height() - 6) / 2; x = r.x() + cc * (w + 6); y = r.y() + rr * (h + 6)
                p.setBrush(tile); p.drawRoundedRect(QRectF(x, y, w, h), 4, 4); p.setBrush(grey if k == 4 else green); p.drawRect(QRectF(x, y, w, 3))
        elif self.key == "table":
            for k in range(7):
                y = r.y() + k * (r.height() / 7)
                p.setBrush(gold if k in (0, 3) else tile); p.drawRoundedRect(QRectF(r.x(), y, r.width(), r.height() / 7 - 3), 2, 2)
        else:
            d = min(16.0, (r.width() - 30) / 6)
            for k in range(12):
                rr, cc = divmod(k, 6); p.setBrush(green if k not in (4, 9) else grey)
                p.drawEllipse(QRectF(r.x() + 6 + cc * (r.width() - 12) / 6, r.y() + 8 + rr * (r.height() / 2), d, d))


class DutySettings(QWidget):
    """صفحة الإعداد نفسها. win = النافذة الرئيسية (لتطبيق التغيير فوراً)."""
    def __init__(self, win, repo):
        super().__init__(); self.win, self.repo = win, repo; self.user = getattr(win, "user", None) or {"id": 0, "role": "admin", "perms": "*"}
        self.setStyleSheet(_qss()); self.admin = uiprefs.is_admin(self.user)
        self.allowed = self.admin or uiprefs.can(repo, self.user, "cards")
        p = uiprefs.load(repo, self.user); self.opts = copy.deepcopy(p.get("duty") or uiprefs.normalize_duty({})); self.period = int(p.get("duty_period", 6))
        self.scope = "all" if self.admin else "me"; self._ui = {}
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(12)
        t = QLabel(T("المداومون الآن: طريقة العرض")); t.setObjectName("dstitle"); v.addWidget(t)
        s = QLabel(T("اختر الشكل المناسب لك، ويمكنك العودة للشكل الحالي في أي وقت. يُطبَّق التغيير فوراً على الشاشة الرئيسية ويُحفظ تلقائياً."))
        s.setObjectName("dssub"); s.setWordWrap(True); v.addWidget(s)
        if not self.allowed:
            n = QLabel(T("لم يسمح لك المدير بتخصيص الواجهة، يمكنك طلب ذلك منه.")); n.setObjectName("dsnote"); v.addWidget(n)
        row = QHBoxLayout(); row.setSpacing(10); self.cards = {}
        for k, title, desc in uiprefs.DUTY_MODES:
            c = ModeCard(k, title, desc, k == "classic"); c.picked.connect(lambda key: self._set("mode", key)); c.setEnabled(self.allowed)
            row.addWidget(c, 1); self.cards[k] = c
        v.addLayout(row)
        g = QGridLayout(); g.setSpacing(12)
        b1 = self._box("building", "الأقسام", [
            ("شريط الأقسام فوق الأسماء (من متصل الآن)", self._switch("strip")),
            ("الأقسام الخالية حالياً", self._combo("empty")),
            ("ترتيب الأقسام", self._combo("order")),
            ("الأقسام المعروضة", self._depts()),
            ("طي القسم بكبسة على اسمه", self._switch("collapse"))])
        b2 = self._box("users", "الأسماء والبطاقات", [
            ("شكل الاسم", self._seg("name")),
            ("تحت الاسم", self._combo("under")),
            ("صورة الموظف أو الحرفين", self._combo("avatar")),
            ("حجم البطاقة", self._seg("size")),
            ("ترتيب الموظفين", self._combo("sort"))])
        b3 = self._box("timer", "الحركة والتحديث", [
            ("مدة التقليب (طريقة التقليب)", self._period()),
            ("توقف التقليب لما يكون الماوس فوقها", self._switch("hover_pause")),
            ("وميض عند كل بصمة جديدة", self._switch("blink"))])
        b4 = self._box("search", "ما يظهر", [
            ("المتأخرين بلون مختلف", self._switch("late_color")),
            ("من غادروا", self._combo("left")),
            ("من في إجازة أو مهمة", self._switch("leave")),
            ("الضغط على الاسم يفتح", self._combo("click")),
            ("الإعداد لـ", self._scope())])
        g.addWidget(b1, 0, 0); g.addWidget(b2, 0, 1); g.addWidget(b3, 1, 0); g.addWidget(b4, 1, 1)
        for c in range(2):
            g.setColumnStretch(c, 1)
        v.addLayout(g)
        bh = QHBoxLayout(); bh.setSpacing(10)
        pv = QPushButton(T("معاينة على الرئيسية")); pv.setObjectName("dsbtn"); pv.setCursor(Qt.PointingHandCursor); pv.clicked.connect(self._preview)
        rs = QPushButton(T("رجوع للإعدادات الأصلية")); rs.setObjectName("dsbtn"); rs.setCursor(Qt.PointingHandCursor); rs.clicked.connect(self.reset); rs.setEnabled(self.allowed)
        self.saved = QLabel(""); self.saved.setObjectName("dssub")
        bh.addWidget(pv); bh.addWidget(rs); bh.addWidget(self.saved, 1); v.addLayout(bh); v.addStretch()
        self._sync()

    # ---------------------------------------------------------- أدوات
    def _box(self, icon, title, rows):
        f = QFrame(); f.setObjectName("dsbox"); f.setProperty("royal_fixed", True); lv = QVBoxLayout(f); lv.setContentsMargins(18, 12, 18, 12); lv.setSpacing(0)
        h = QHBoxLayout(); h.setSpacing(8); ic = QLabel(); ic.setPixmap(design2.pix(icon, 18, "#A1700F", 2.0)); h.addWidget(ic)
        t = QLabel(T(title)); t.setObjectName("dsh"); h.addWidget(t); h.addStretch(); lv.addLayout(h)
        for n, (label, w) in enumerate(rows):
            r = QHBoxLayout(); r.setContentsMargins(0, 7, 0, 7); r.setSpacing(10)
            k = QLabel(T(label)); k.setObjectName("dsk"); k.setWordWrap(True); r.addWidget(k, 1); r.addWidget(w); lv.addLayout(r)
            if n < len(rows) - 1:
                ln = QFrame(); ln.setObjectName("dsline"); lv.addWidget(ln)
            w.setEnabled(self.allowed and w.isEnabled())
        lv.addStretch()
        return f

    def _switch(self, key):
        sw = Switch(self.opts.get(key)); sw.toggled.connect(lambda on, k=key: self._set(k, bool(on))); self._ui[key] = sw
        return sw

    def _combo(self, key):
        cb = QComboBox(); cb.setCursor(Qt.PointingHandCursor)
        for val, text in OPTS[key]:
            cb.addItem(T(text), val)
        cb.activated.connect(lambda _i, c=cb, k=key: self._set(k, c.currentData())); self._ui[key] = cb
        return cb

    def _seg(self, key):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6); bs = {}
        for val, text in OPTS[key]:
            b = QPushButton(T(text)); b.setObjectName("dsseg"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=key, x=val: self._set(k, x)); h.addWidget(b); bs[val] = b
        w._bs = bs; self._ui[key] = w
        return w

    def _period(self):
        cb = QComboBox(); cb.setCursor(Qt.PointingHandCursor)
        for val, text in PERIODS:
            cb.addItem(T(text), val)
        cb.activated.connect(lambda _i: self._set_period(cb.currentData())); self._ui["period"] = cb
        return cb

    def _scope(self):
        w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6); bs = {}
        for val, text in (("all", "كل المستخدمين"), ("me", "أنا فقط")):
            b = QPushButton(T(text)); b.setObjectName("dsseg"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, x=val: self._set_scope(x)); h.addWidget(b); bs[val] = b
        if not self.admin:
            bs["all"].setEnabled(False); bs["all"].setToolTip(T("للمدير فقط"))
        w._bs = bs; self._ui["scope"] = w
        return w

    def _dept_names(self):
        try:
            return [d["name_ar"] for d in self.repo.departments()]
        except Exception:
            return []

    def _depts(self):
        b = QToolButton(); b.setObjectName("dsdepts"); b.setPopupMode(QToolButton.InstantPopup); b.setCursor(Qt.PointingHandCursor)
        m = QMenu(b); b.setMenu(m); m.aboutToShow.connect(lambda: self._fill_depts(m)); self._ui["depts"] = b
        return b

    def _fill_depts(self, m):
        m.clear(); names = self._dept_names(); pick = set(self.opts.get("depts") or [])
        a = m.addAction(T("كل الأقسام")); a.setCheckable(True); a.setChecked(not pick); a.triggered.connect(lambda: self._set("depts", []))
        m.addSeparator()
        for n in names:
            x = m.addAction(n); x.setCheckable(True); x.setChecked(n in pick); x.triggered.connect(lambda on, nn=n: self._toggle_dept(nn, on))

    def _toggle_dept(self, name, on):
        cur = [x for x in (self.opts.get("depts") or [])]
        if on and name not in cur:
            cur.append(name)
        elif not on:
            cur = [x for x in cur if x != name]
        self._set("depts", cur)

    # ---------------------------------------------------------- حالة وحفظ
    def _sync(self):
        for k, c in self.cards.items():
            c.set_sel(k == self.opts.get("mode"))
        for k, w in self._ui.items():
            w.blockSignals(True)
            if isinstance(w, Switch):
                w.setChecked(bool(self.opts.get(k)))
            elif isinstance(w, QComboBox):
                val = self.period if k == "period" else self.opts.get(k); i = w.findData(val); w.setCurrentIndex(max(0, i))
            elif hasattr(w, "_bs"):
                val = self.scope if k == "scope" else self.opts.get(k)
                for x, b in w._bs.items():
                    b.setChecked(x == val)
            elif k == "depts":
                n = len(self._dept_names()); pick = self.opts.get("depts") or []
                w.setText((T("كل الأقسام (%d)") % n if not pick else T("%d من %d أقسام") % (len(pick), n)) + "  ▾")
            w.blockSignals(False)

    def _set(self, key, val):
        if not self.allowed:
            return
        self.opts[key] = val; self._sync(); self._save()

    def _set_period(self, val):
        self.period = int(val); self._sync(); self._save()

    def _set_scope(self, val):
        self.scope = val if (val == "me" or self.admin) else "me"; self._sync(); self._save()

    def _save(self):
        if not self.allowed:
            return
        self.opts = uiprefs.save_duty(self.repo, self.user, self.opts, self.scope == "all", self.period)
        self.saved.setText("✓ " + (T("انحفظ لكل المستخدمين") if self.scope == "all" else T("حُفظ لك")))
        if self.win is not None and hasattr(self.win, "apply_ui_prefs"):
            try:
                self.win.apply_ui_prefs()
            except Exception:
                pass

    def reset(self):
        self.opts = uiprefs.normalize_duty({}); self.period = 6; self._sync(); self._save()

    def _preview(self):
        if self.win is not None and hasattr(self.win, "open"):
            self.win.open("home")
