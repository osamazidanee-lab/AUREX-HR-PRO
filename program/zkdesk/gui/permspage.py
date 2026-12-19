"""101.1.0: صفحة صلاحيات المستخدم الكاملة (التصميم المعتمد).

فوق: بطاقات قوائم البرنامج (الموظفون، الحضور، الرواتب...) ولكل قائمة شريط بنسبة المباشر/بموافقة المدير/الممنوع.
يمين: صفحات القائمة المختارة ولكل صفحة مفتاح «ظاهرة/مخفية». الوسط: الصفحة المختارة، البيانات داخلها (مشاهدة/مقنّعة/إخفاء
ومعها التعديل: مباشر/بموافقة المدير/ممنوع) والأزرار والعمليات فيها (مباشر/بموافقة المدير/ممنوع).

هالملف واجهة بس: الحالة نفسها محفوظة بنافذة المستخدم (hr_pages.UserDialog): مربعات cb (المفاتيح وظهور الأقسام)،
acb (المنع التفصيلي «-act.<القسم>.<العملية>»)، apr (مفاتيح «بموافقة المدير») وجدول الحقول fgrid (fieldperms)."""
import html as _html

from PySide6.QtCore import QRectF, QSize, Qt, Signal
from PySide6.QtGui import QColor, QPainter
from PySide6.QtWidgets import (QApplication, QCheckBox, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QSizePolicy,
                               QVBoxLayout, QWidget)

from .. import fieldperms as FP, perms
from ..i18n import T as _T, get_lang

# كلمات معناها هون غير معناها العام بالبرنامج («مباشر» = يُحفظ فوراً، مش «بث مباشر»)
_EN = {"مباشر": "Direct", "التعديل": "Editing"}


def T(ar, lang=None):
    if (lang or get_lang()) == "en" and ar in _EN:
        return _EN[ar]
    return _T(ar, lang)

# ------------------------------------------------------------------ الألوان (نهاري / ليلي)
PAL = {
    False: {"bg": "#F6F5FB", "card": "#FFFFFF", "line": "#ECEAF5", "text": "#1F1B3A", "sub": "#5E5A78", "accent": "#5B3CC4", "accent_bg": "#F1ECFF",
            "head1": "#EEE9FB", "head2": "#FDF1E8", "seg": "#F2F1F8", "g": "#157F3D", "g_bg": "#E9FBF0", "g_bd": "#9FE0B6",
            "a": "#92560A", "a_bg": "#FFF6DD", "a_bd": "#F1CF7E", "r": "#B42318", "r_bg": "#FEEFEF", "r_bd": "#F4B0B0",
            "v": "#1D4ED8", "k_bg": "#2F3552", "k": "#FFFFFF", "off": "#9A97B0", "bar_g": "#6FDC9A", "bar_a": "#F7CF52", "bar_r": "#F59AA0"},
    True: {"bg": "#12152A", "card": "#1B1F38", "line": "#2C3155", "text": "#ECEBFA", "sub": "#B4B1CE", "accent": "#B9A6FF", "accent_bg": "#2B2552",
           "head1": "#221D45", "head2": "#2E2232", "seg": "#232845", "g": "#7BE6A6", "g_bg": "#143424", "g_bd": "#2F7A4D",
           "a": "#F6D27A", "a_bg": "#3A2E12", "a_bd": "#7A5D1E", "r": "#FCA5A5", "r_bg": "#3F1A1D", "r_bd": "#7F2D2D",
           "v": "#93C5FD", "k_bg": "#E5E7F5", "k": "#141833", "off": "#8C89A8", "bar_g": "#3FBF78", "bar_a": "#E0B43A", "bar_r": "#E0707A"},
}


def pal():
    from . import theme
    return PAL[bool(theme.DARK)]


def qss(p):
    return """
QWidget#pp_root, QWidget#pp_tab, QScrollArea#pp_scroll > QWidget > QWidget {{ background:{bg}; }}
QFrame#pp_head {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 {head2},stop:1 {head1}); border:none; border-bottom:1px solid {line}; }}
QFrame#pp_card {{ background:{card}; border:1px solid {line}; border-radius:16px; }}
QLabel {{ color:{text}; background:transparent; }}
QLabel#pp_title {{ font-size:21px; font-weight:900; color:{text}; }}
QLabel#pp_h2 {{ font-size:16px; font-weight:900; color:{text}; }}
QLabel#pp_h3 {{ font-size:14px; font-weight:800; color:{text}; }}
QLabel#pp_sub {{ font-size:12px; color:{sub}; }}
QLabel#pp_crumb {{ font-size:12px; font-weight:800; color:{accent}; }}
QLabel#pp_colhead {{ font-size:12px; font-weight:800; color:{sub}; }}
QLabel#pp_avatar {{ background:{accent_bg}; color:{accent}; border:2px solid {accent}; border-radius:28px; font-size:24px; font-weight:900; }}
QLabel#pp_note {{ font-size:12px; color:{sub}; }}
QLabel#pp_viewonly {{ font-size:12px; color:{sub}; }}
QPushButton#pp_ghost {{ background:{card}; color:{text}; border:1px solid {line}; border-radius:12px; padding:8px 14px; font-weight:800; }}
QPushButton#pp_ghost:hover {{ border-color:{accent}; }}
QPushButton#pp_link {{ background:{card}; color:{accent}; border:1px solid {line}; border-radius:10px; padding:4px 10px; font-weight:800; }}
QPushButton#pp_save {{ background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #7C5CFF,stop:1 #5B3CC4); color:#FFFFFF; border:none; border-radius:12px;
    padding:10px 20px; font-weight:900; font-size:14px; }}
QPushButton#pp_save:disabled {{ background:{off}; }}
QPushButton#pp_menu {{ background:{card}; border:1px solid {line}; border-radius:16px; text-align:right; }}
QPushButton#pp_menu:hover {{ border-color:{accent}; }}
QPushButton#pp_menu:checked {{ border:2px solid {accent}; background:{card}; }}
QFrame#pp_pagerow {{ background:{card}; border:none; border-bottom:1px solid {line}; }}
QFrame#pp_pagerow[sel="1"] {{ background:{accent_bg}; }}
QFrame#pp_row {{ background:transparent; border:none; border-top:1px solid {line}; }}
QFrame#pp_seg {{ background:{seg}; border:none; border-radius:12px; }}
QPushButton#pp_opt {{ background:transparent; border:1px solid transparent; border-radius:10px; padding:4px 8px; font-weight:800; color:{sub}; }}
QPushButton#pp_opt:hover {{ border-color:{line}; }}
QPushButton#pp_opt:disabled {{ color:{off}; }}
QPushButton#pp_opt[tone="g"]:checked {{ background:{g_bg}; border-color:{g_bd}; color:{g}; }}
QPushButton#pp_opt[tone="a"]:checked {{ background:{a_bg}; border-color:{a_bd}; color:{a}; }}
QPushButton#pp_opt[tone="r"]:checked {{ background:{r_bg}; border-color:{r_bd}; color:{r}; }}
QPushButton#pp_opt[tone="v"]:checked {{ background:{card}; border-color:{line}; color:{v}; }}
QPushButton#pp_opt[tone="k"]:checked {{ background:{k_bg}; border-color:{k_bg}; color:{k}; }}
QLabel#pp_optt {{ font-weight:800; font-size:13px; color:{sub}; }}
QLabel#pp_opts {{ font-size:11px; color:{off}; }}
QLabel#pp_optt[tone="g"][on="1"], QLabel#pp_opts[tone="g"][on="1"] {{ color:{g}; }}
QLabel#pp_optt[tone="a"][on="1"], QLabel#pp_opts[tone="a"][on="1"] {{ color:{a}; }}
QLabel#pp_optt[tone="r"][on="1"], QLabel#pp_opts[tone="r"][on="1"] {{ color:{r}; }}
QLineEdit#pp_find {{ background:{card}; color:{text}; border:1px solid {line}; border-radius:12px; padding:7px 12px; }}
QTabWidget#pp_tabs::pane {{ border:none; background:{bg}; }}
QTabWidget#pp_tabs > QTabBar::tab {{ background:transparent; color:{sub}; border:1px solid transparent; border-radius:14px; padding:7px 16px; margin:4px 3px;
    font-weight:800; }}
QTabWidget#pp_tabs > QTabBar::tab:selected {{ background:{card}; color:{accent}; border:1px solid {accent}; }}
""".format(**p)


def _lab(text, name="", wrap=False):
    l = QLabel(text)
    if name:
        l.setObjectName(name)
    l.setWordWrap(wrap)
    if wrap:
        l.setMinimumWidth(10)
    return l


def card():
    f = QFrame(); f.setObjectName("pp_card"); return f


# ------------------------------------------------------------------ ما في كل صفحة: البيانات (حقول fieldperms) والعمليات
ACT_TEXT = {"add": ("إضافة", "الأزرار التي تضيف سجلاً جديداً في هذه الصفحة"),
            "edit": ("تعديل", "الأزرار التي تعدّل سجلاً موجوداً"),
            "delete": ("حذف", "الأزرار التي تحذف سجلاً"),
            "approve": ("اعتماد", "اعتماد الطلبات أو رفضها"),
            "export": ("طباعة وتصدير", "طباعة الجدول أو تصديره إلى PDF أو Excel")}


def _row(kind, rid, label, desc="", base=None, op=None):
    return {"kind": kind, "id": rid, "label": label, "desc": desc, "base": base, "op": op}


_PUNCH = [_row("act", "add", "إضافة بصمة يدوية", "تسجيل حضور أو انصراف يدوياً بسبب", "punch.manual", "punch.add"),
          _row("act", "edit", "تعديل وقت بصمة", "تصحيح وقت بصمة موجودة بسبب إجباري", "punch.edit", "punch.edit"),
          _row("act", "delete", "حذف بصمة", "حذف بصمة خاطئة بسبب إجباري", "punch.edit", "punch.delete")]

# صفحات إلها عمليات بأسماء خاصة (الباقي: العمليات العامة لكل صفحة)
PAGE_ACTIONS = {
    "employees": [_row("act", "add", "إضافة موظف جديد", "يضيف الموظف ويرسله لأجهزة البصمة", "employees.add"),
                  _row("act", "edit", "تعديل بيانات موظف", "حسب صلاحية كل حقل في البيانات أعلاه", "employees.edit", "emp.edit"),
                  _row("op", "emp.active", "إيقاف موظف أو إعادة تفعيله", "يوقف بصمته على الأجهزة", "employees.edit", "emp.active"),
                  _row("act", "delete", "حذف موظف", "يحذفه من البرنامج ومن الأجهزة", "employees.delete"),
                  _row("key", "employees.hours", "تعديل وقت دوام موظف محدد", "دوام خاص لموظف واحد"),
                  _row("act", "export", *ACT_TEXT["export"])],
    "reports": _PUNCH + [_row("act", "export", *ACT_TEXT["export"])],
    "attsearch": _PUNCH + [_row("act", "export", *ACT_TEXT["export"])],
}
# مفاتيح عامة إلها مكان طبيعي بصفحة (بتنضاف تحت عمليات الصفحة)
PAGE_KEYS = {"devices": [("devices.ops", "سحب وإرسال وضبط وقت الجهاز")], "doors": [("doors.control", "فتح الأبواب والتحكم بها عن بُعد")],
             "changes": [("audit.undo", "التراجع عن تعديل من سجل التعديلات")]}
APPROVE_BASE = {"leaves": "leaves.approve"}

PAGE_FIELDS = {
    "employees": ("national_id", "phone", "email", "address", "birth_date", "id_photo", "base_salary", "allowances", "bank"),
    "files": ("id_photo", "national_id"),
    "contracts": ("base_salary", "allowances"),
    "letters": ("base_salary", "allowances"),
    "payroll": ("base_salary", "allowances", "ot_pay", "deductions", "bonuses", "loans", "net_pay", "bank"),
    "payclose": ("net_pay", "bank"),
    "ledger": ("net_pay", "loans", "deductions", "bonuses"),
    "raises": ("base_salary", "allowances"),
    "loans": ("loans",),
    "adjust": ("bonuses", "deductions", "ot_pay"),
    "overtime": ("ot_pay",),
    "eos": ("base_salary", "net_pay"),
    "paycost": ("base_salary", "ot_pay", "net_pay"),
}
FIELD_DESC = {"personal": "بيانات شخصية", "free": "بيانات الموظف", "money": "بيانات مالية", "pay": "نتيجة حساب الراتب", "loans": "من السلف المسجّلة"}


def actions_for(sec):
    """قائمة صفوف العمليات لصفحة."""
    if sec in PAGE_ACTIONS:
        rows = list(PAGE_ACTIONS[sec])
    else:
        rows = []
        for a, _ in perms.ACTIONS:
            if a == "approve" and sec not in perms.APPROVE_SECTIONS:
                continue
            rows.append(_row("act", a, ACT_TEXT[a][0], ACT_TEXT[a][1], APPROVE_BASE.get(sec) if a == "approve" else None))
    for k, d in PAGE_KEYS.get(sec, ()):
        rows.append(_row("key", k, perms.LABEL.get(k, k), d))
    return rows


def fields_for(sec):
    return tuple(k for k in PAGE_FIELDS.get(sec, ()) if k in FP.LABEL)


def _only(items, q, name):
    """مع البحث: لو في عناصر بتطابق، بس هي؛ وإلا الكل (الصفحة نفسها طابقت)."""
    hit = [x for x in items if q and q in str(name(x)).casefold()]
    return hit or list(items)


# ------------------------------------------------------------------ قراءة/كتابة الحالة (m = نافذة المستخدم)
def _key_on(m, k):
    if m.is_admin_role():
        return True
    c = m.cb.get(k)
    return bool(c is not None and c.isChecked())


def sec_on(m, sec):
    return _key_on(m, perms.sec(sec))


def row_mode(m, sec, r):
    """«direct» أو «approval» أو «denied»."""
    if m.is_admin_role():
        return "direct"
    if not sec_on(m, sec):
        return "denied"
    kind = r["kind"]
    if kind == "act":
        ac = m.acb.get((sec, r["id"]))
        if ac is not None and not ac.isChecked():
            return "denied"
        if r["base"] and not _key_on(m, r["base"]):
            return "denied"
    elif kind == "key":
        if not _key_on(m, r["id"]):
            return "denied"
    elif kind == "op":
        if not _key_on(m, r["base"]):
            return "denied"
    if r["op"] and perms.apr_key(r["op"]) in m.apr:
        return "approval"
    return "direct"


def set_row_mode(m, sec, r, mode):
    m._quiet(True)
    try:
        on = mode != "denied"
        if r["kind"] == "act":
            ac = m.acb.get((sec, r["id"]))
            if ac is not None:
                ac.setChecked(on)
            if on and r["base"] and r["base"] in m.cb:
                m.cb[r["base"]].setChecked(True)
        elif r["kind"] == "key" and r["id"] in m.cb:
            m.cb[r["id"]].setChecked(on)
        if r["op"]:
            (m.apr.add if mode == "approval" else m.apr.discard)(perms.apr_key(r["op"]))
    finally:
        m._quiet(False)
    m._summary()


def field_state(m, f):
    """(مشاهدة: show/mask/hide، تعديل: direct/approval/denied/None للمحسوب)."""
    lv = m.fgrid.levels().get(f, FP.EDIT) if not m.is_admin_role() else FP._cap(f, FP.EDIT)
    vis = "show" if lv >= FP.VIEW else ("mask" if lv == FP.MASK else "hide")
    if f in FP.COMPUTED:
        return vis, None
    if lv >= FP.EDIT:
        return vis, ("approval" if perms.field_apr_key(f) in m.apr and not m.is_admin_role() else "direct")
    return vis, "denied"


def set_field(m, f, vis=None, edit=None):
    cur_vis, cur_edit = field_state(m, f)
    vis = vis or cur_vis
    if vis == "hide":
        lv = FP.HIDDEN
    elif vis == "mask":
        lv = FP.MASK
    else:
        e = edit or (cur_edit if cur_vis == "show" else "denied") or "denied"
        lv = FP.EDIT if e in ("direct", "approval") else FP.VIEW
        edit = e
    (m.apr.add if (lv == FP.EDIT and edit == "approval") else m.apr.discard)(perms.field_apr_key(f))
    m.fgrid._pick(f, lv)                     # بيبعث changed → _summary


# ------------------------------------------------------------------ عناصر الواجهة
class Choice(QFrame):
    """أزرار اختيار متلاصقة (مباشر / بموافقة المدير / ممنوع...) بعنوان وسطر صغير تحته."""
    picked = Signal(str)

    def __init__(self, opts, min_w=92):
        super().__init__(); self.setObjectName("pp_seg")
        h = QHBoxLayout(self); h.setContentsMargins(4, 4, 4, 4); h.setSpacing(2)
        self.btns, self.labs, self.cur = {}, {}, None
        for key, title, sub, tone in opts:
            b = QPushButton(); b.setObjectName("pp_opt"); b.setProperty("tone", tone); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.setMinimumWidth(min_w)
            if sub:
                lay = QVBoxLayout(b); lay.setContentsMargins(6, 3, 6, 3); lay.setSpacing(0)
                t, s = _lab(T(title), "pp_optt"), _lab(T(sub), "pp_opts")
                for l_ in (t, s):
                    l_.setAlignment(Qt.AlignCenter); l_.setProperty("tone", tone); l_.setAttribute(Qt.WA_TransparentForMouseEvents); lay.addWidget(l_)
                b.setMinimumHeight(46); self.labs[key] = (t, s); b.setAccessibleName(T(title))
                b.setMinimumWidth(max(min_w, max(t.sizeHint().width(), s.sizeHint().width()) + 18))
            else:
                b.setText(T(title)); b.setMinimumHeight(34)
            b.clicked.connect(lambda _=False, k=key: self._click(k)); h.addWidget(b); self.btns[key] = b

    def _click(self, key):
        want = key
        self.set(self.cur)                    # الحالة الفعلية بتنكتب من النافذة بعد الاختيار
        if want != self.cur:
            self.picked.emit(want)

    def set(self, key):
        self.cur = key
        for k, b in self.btns.items():
            on = k == key
            if b.isChecked() != on:
                b.setChecked(on)
            for l_ in self.labs.get(k, ()):
                v = "1" if on else "0"
                if l_.property("on") != v:
                    l_.setProperty("on", v); l_.style().unpolish(l_); l_.style().polish(l_)

    def enable(self, key, on, tip=""):
        b = self.btns.get(key)
        if b is not None:
            b.setEnabled(on); b.setToolTip(tip)


MODE_OPTS = [("direct", "مباشر", "يُحفظ فوراً", "g"), ("approval", "بموافقة المدير", "يُرسل كطلب", "a"), ("denied", "ممنوع", "الزر مخفي عنه", "r")]
EDIT_OPTS = [("direct", "مباشر", "يُحفظ فوراً", "g"), ("approval", "بموافقة المدير", "يُرسل كطلب", "a"), ("denied", "ممنوع", "للعرض فقط", "r")]
VIS_OPTS = [("show", "مشاهدة", "", "v"), ("mask", "مقنّعة", "", "v"), ("hide", "إخفاء", "", "k")]
NO_APPROVAL = "هذه العملية تُنفّذ مباشرة أو تُمنع فقط"


class Switch(QCheckBox):
    """مفتاح صغير بنفسجي (ظاهرة/مخفية)."""
    def __init__(self):
        super().__init__(); self.setCursor(Qt.PointingHandCursor); self.setFixedSize(42, 24)

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def sizeHint(self):
        return QSize(42, 24)

    def paintEvent(self, ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); c = pal()
        if not self.isEnabled():
            p.setOpacity(.45)
        on = self.isChecked(); r = QRectF(1, 2, 40, 20)
        p.setPen(Qt.NoPen); p.setBrush(QColor(c["accent"] if on else c["line"])); p.drawRoundedRect(r, 10, 10)
        rtl = self.layoutDirection() == Qt.RightToLeft
        right = (not on) if rtl else on
        x = r.right() - 18 if right else r.left() + 2
        p.setBrush(QColor("#FFFFFF")); p.drawEllipse(QRectF(x, r.top() + 2, 16, 16))


class Bar(QWidget):
    """شريط نسب: أخضر مباشر، أصفر بموافقة، أحمر ممنوع."""
    def __init__(self):
        super().__init__(); self.setFixedHeight(8); self.parts = (0, 0, 1)

    def set(self, d, a, r):
        self.parts = (d, a, r); self.update()

    def paintEvent(self, ev):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); c = pal()
        tot = sum(self.parts) or 1; w = self.width() - 1; rtl = self.layoutDirection() == Qt.RightToLeft
        x = 0.0
        for n, col in zip(self.parts, (c["bar_g"], c["bar_a"], c["bar_r"])):
            if not n:
                continue
            ww = w * n / tot
            rx = (w - x - ww) if rtl else x
            p.setPen(Qt.NoPen); p.setBrush(QColor(col)); p.drawRoundedRect(QRectF(rx, 0, max(ww - 2, 2), 7), 3.5, 3.5)
            x += ww


class MenuCard(QPushButton):
    def __init__(self, name, n_pages):
        super().__init__(); self.setObjectName("pp_menu"); self.setCheckable(True); self.setCursor(Qt.PointingHandCursor)
        self.setMinimumHeight(78); self.setMinimumWidth(150); self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed)
        v = QVBoxLayout(self); v.setContentsMargins(14, 8, 14, 8); v.setSpacing(5)
        top = QHBoxLayout(); self.title = _lab(T(name), "pp_h3"); self.count = _lab("", "pp_sub")
        top.addWidget(self.title); top.addStretch(); top.addWidget(self.count); v.addLayout(top)
        self.bar = Bar(); v.addWidget(self.bar)
        self.pct = _lab("", "pp_sub"); v.addWidget(self.pct)
        for w_ in (self.title, self.count, self.pct, self.bar):
            w_.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.n_pages = n_pages

    def set_stats(self, shown, d, a, r):
        tot = (d + a + r) or 1
        self.count.setText(T("%d من %d ظاهرة") % (shown, self.n_pages))
        self.pct.setText(T("مباشر %d%%") % round(100 * d / tot) + "   " + T("بموافقة %d%%") % round(100 * a / tot))
        self.bar.set(d, a, r)
        self.title.setStyleSheet("color:%s" % pal()["accent"] if self.isChecked() else "")


class PageRow(QFrame):
    clicked = Signal(str)

    def __init__(self, key, title):
        super().__init__(); self.key, self.title_txt = key, title
        self.setObjectName("pp_pagerow"); self.setCursor(Qt.PointingHandCursor); self.setAttribute(Qt.WA_StyledBackground, True)
        h = QHBoxLayout(self); h.setContentsMargins(14, 9, 12, 9); h.setSpacing(10)
        tv = QVBoxLayout(); tv.setSpacing(2)
        self.title = _lab(title, "pp_h3"); self.state = _lab("", "pp_sub")
        tv.addWidget(self.title); tv.addWidget(self.state); h.addLayout(tv, 1)
        self.sw = Switch(); h.addWidget(self.sw, 0, Qt.AlignVCenter)

    def mousePressEvent(self, e):
        self.clicked.emit(self.key); super().mousePressEvent(e)

    def set_sel(self, on):
        v = "1" if on else "0"
        if self.property("sel") != v:
            self.setProperty("sel", v); self.style().unpolish(self); self.style().polish(self)

    def set_state(self, shown, d, a, view_only):
        c = pal(); f = self.title.font(); f.setStrikeOut(not shown); self.title.setFont(f)
        self.title.setStyleSheet("" if shown else "color:%s" % c["off"])
        if not shown:
            txt, col = T("مخفية عنه"), c["off"]
        else:
            parts = [T("ظاهرة له")]
            if d:
                parts.append(T("%d مباشر") % d)
            if a:
                parts.append(T("%d بموافقة") % a)
            if not d and not a:
                parts.append(T("مشاهدة فقط") if view_only else T("دون عمليات"))
            txt, col = " · ".join(parts), c["g"]
        self.state.setText(txt); self.state.setStyleSheet("color:%s;font-weight:800" % col)
        if self.sw.isChecked() != shown:
            self.sw.blockSignals(True); self.sw.setChecked(shown); self.sw.blockSignals(False); self.sw.update()


class Board(QWidget):
    """تبويب «الصفحات والأزرار» + بطاقات القوائم (self.cards تنحط فوق التبويبات)."""
    def __init__(self, m, groups, titles):
        super().__init__(); self.m, self.groups, self.titles = m, groups, titles
        self.setObjectName("pp_tab")
        self.menu_of = {k: g for g, keys in groups for k in keys}
        self.cur_menu = groups[0][0] if groups else ""
        self.cur_page = groups[0][1][0] if groups and groups[0][1] else None
        # ---- بطاقات القوائم
        self.cards = QWidget(); self.cards.setObjectName("pp_tab"); ch = QHBoxLayout(self.cards); ch.setContentsMargins(18, 10, 18, 6); ch.setSpacing(10)
        self.menu_cards = {}
        for g, keys in groups:
            mc = MenuCard(g, len(keys)); mc.clicked.connect(lambda _=False, g=g: self.pick_menu(g)); ch.addWidget(mc); self.menu_cards[g] = mc
        # ---- الجسم
        v = QVBoxLayout(self); v.setContentsMargins(18, 6, 18, 8); v.setSpacing(8)
        top = QHBoxLayout()
        self.hint = _lab(T("اختر القائمة من البطاقات أعلاه، ثم اختر الصفحة لتحدد ما يظهر فيها وما يعمله"), "pp_h3", wrap=True)
        top.addWidget(self.hint, 1)
        self.find = QLineEdit(); self.find.setObjectName("pp_find"); self.find.setClearButtonEnabled(True)
        self.find.setPlaceholderText(T("ابحث عن صفحة أو حقل، مثل «الراتب»")); self.find.setMinimumWidth(300); self.find.setMaximumWidth(380)
        top.addWidget(self.find); v.addLayout(top)
        body = QHBoxLayout(); body.setSpacing(14); v.addLayout(body, 1)
        # يمين: صفحات القائمة
        side = card(); side.setFixedWidth(300); sv = QVBoxLayout(side); sv.setContentsMargins(0, 12, 0, 8); sv.setSpacing(0)
        self.side_title = _lab("", "pp_h2"); self.side_sub = _lab(T("لكل صفحة: تظهر له أو تُخفى عنه"), "pp_sub")
        for w_ in (self.side_title, self.side_sub):
            w_.setContentsMargins(16, 0, 16, 0); sv.addWidget(w_)
        sv.addSpacing(8)
        ss = QScrollArea(); ss.setObjectName("pp_scroll"); ss.setWidgetResizable(True); ss.setFrameShape(QFrame.NoFrame)
        ss.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        lw = QWidget(); self.list_l = QVBoxLayout(lw); self.list_l.setContentsMargins(0, 0, 0, 0); self.list_l.setSpacing(0)
        self.page_rows = {}
        for g, keys in groups:
            for k in keys:
                pr = PageRow(k, titles.get(k, k)); pr.clicked.connect(self.pick_page)
                pr.sw.toggled.connect(lambda on, k=k: self._set_visible(k, on)); self.list_l.addWidget(pr); self.page_rows[k] = pr
        self.empty = _lab(T("لا توجد نتائج"), "pp_sub"); self.empty.setAlignment(Qt.AlignCenter); self.list_l.addWidget(self.empty)
        self.list_l.addStretch(); ss.setWidget(lw); sv.addWidget(ss, 1)
        body.addWidget(side)
        # الوسط: الصفحة المختارة
        self.main = QScrollArea(); self.main.setObjectName("pp_scroll"); self.main.setWidgetResizable(True); self.main.setFrameShape(QFrame.NoFrame)
        self.main.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        body.addWidget(self.main, 1)
        self._syncers = []
        self.find.textChanged.connect(self.filter)
        self.pick_menu(self.cur_menu, build=False); self.build_page()

    # ---------- اختيار
    def pick_menu(self, g, build=True):
        if g not in dict(self.groups):
            return
        self.cur_menu = g
        if self.find.text():
            self.find.blockSignals(True); self.find.clear(); self.find.blockSignals(False)
        for name, mc in self.menu_cards.items():
            mc.setChecked(name == g)
        self.side_title.setText(T("صفحات %s") % T(g))
        keys = dict(self.groups)[g]
        if self.cur_page not in keys and keys:
            self.cur_page = keys[0]
        self.filter("")
        if build:
            self.build_page()
        tabs = getattr(self.m, "tabs", None)
        if tabs is not None and tabs.indexOf(self) >= 0:
            tabs.setCurrentWidget(self)

    def pick_page(self, key):
        self.cur_page = key
        self.build_page()

    def _set_visible(self, key, on):
        c = self.m.cb.get(perms.sec(key))
        if c is not None:
            c.setChecked(on)

    # ---------- البحث
    def _match(self, k, q):
        if not q:
            return True
        hay = [self.titles.get(k, k), T(self.menu_of.get(k, "")), k]
        hay += [T(FP.LABEL[f]) for f in fields_for(k)] + [T(r["label"]) for r in actions_for(k)]
        return any(q in str(x).casefold() for x in hay)

    def filter(self, text):
        q = (text or "").strip().casefold()
        keys = dict(self.groups).get(self.cur_menu, ())
        any_ = False
        for k, pr in self.page_rows.items():
            show = self._match(k, q) if q else k in keys
            pr.setVisible(show); any_ |= show
        self.empty.setVisible(not any_)
        if q:
            self.side_title.setText(T("نتائج البحث"))
            vis = [k for k, pr in self.page_rows.items() if not pr.isHidden()]
            if vis and self.cur_page not in vis:
                self.cur_page = vis[0]
            self.build_page()
        else:
            self.side_title.setText(T("صفحات %s") % T(self.cur_menu))
        return any_

    # ---------- الصفحة المختارة
    def build_page(self):
        old = self.main.takeWidget()
        if old is not None:
            old.deleteLater()
        self._syncers = []
        w = QWidget(); w.setObjectName("pp_tab"); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 6, 8); v.setSpacing(12)
        k = self.cur_page
        if not k:
            v.addWidget(_lab(T("لا توجد صفحات"), "pp_sub")); self.main.setWidget(w); return
        m, q = self.m, self.find.text().strip().casefold()
        locked = m.locked()
        # رأس الصفحة
        hc = card(); hh = QHBoxLayout(hc); hh.setContentsMargins(18, 14, 18, 14); hh.setSpacing(12)
        tv = QVBoxLayout(); tv.setSpacing(3)
        menu = T(self.menu_of.get(k, ""))
        tv.addWidget(_lab("%s ‹ %s" % (menu, self.titles.get(k, k)), "pp_crumb"))
        tv.addWidget(_lab(self.titles.get(k, k), "pp_title"))
        tv.addWidget(_lab(T("تظهر له في قائمة «%s». حدّد البيانات التي يشاهدها داخلها، والأزرار التي يستعملها.") % menu, "pp_sub", wrap=True))
        hh.addLayout(tv, 1)
        pv = QVBoxLayout(); pv.setSpacing(4); pv.addWidget(_lab(T("الصفحة"), "pp_colhead"), 0, Qt.AlignHCenter)
        vis = Choice([("on", "ظاهرة", "", "v"), ("off", "مخفية", "", "k")], 84)
        vis.picked.connect(lambda key, k=k: self._set_visible(k, key == "on")); pv.addWidget(vis); hh.addLayout(pv)
        self._syncers.append(lambda: (vis.set("on" if sec_on(m, k) else "off"), vis.setEnabled(not locked and not m.is_admin_role())))
        v.addWidget(hc)
        # البيانات داخل الصفحة
        fl = _only(fields_for(k), q, lambda f: T(FP.LABEL[f]))
        dc = card(); dv = QVBoxLayout(dc); dv.setContentsMargins(0, 14, 0, 8); dv.setSpacing(0)
        dh = QHBoxLayout(); dh.setContentsMargins(18, 0, 18, 10)
        dtv = QVBoxLayout(); dtv.addWidget(_lab(T("البيانات داخل الصفحة"), "pp_h2"))
        dtv.addWidget(_lab(T("لكل معلومة: مشاهدة أو إخفاء، وإذا شاهدها: هل يعدّلها. الإعداد نفسه يسري في كل الصفحات والتقارير والتصدير والجوال."), "pp_sub", wrap=True))
        dh.addLayout(dtv, 1); dv.addLayout(dh)
        if fl:
            colh = QHBoxLayout(); colh.setContentsMargins(18, 0, 18, 6); colh.addStretch(1)
            a_ = _lab(T("المشاهدة"), "pp_colhead"); a_.setFixedWidth(250); a_.setAlignment(Qt.AlignCenter)
            b_ = _lab(T("التعديل"), "pp_colhead"); b_.setFixedWidth(EDIT_W); b_.setAlignment(Qt.AlignCenter)
            colh.addWidget(a_); colh.addWidget(b_); dv.addLayout(colh)
            for f in fl:
                dv.addWidget(self._field_row(f, locked))
        else:
            dv.addWidget(self._pad(_lab(T("لا توجد بيانات حسّاسة في هذه الصفحة. البيانات المالية والشخصية تُضبط في الصفحات التي تعرضها."), "pp_note", wrap=True)))
        v.addWidget(dc)
        # الأزرار والعمليات
        acts = _only(actions_for(k), q, lambda r: T(r["label"]))
        ac = card(); av = QVBoxLayout(ac); av.setContentsMargins(0, 14, 0, 8); av.setSpacing(0)
        ah = QVBoxLayout(); ah.setContentsMargins(18, 0, 18, 10)
        ah.addWidget(_lab(T("الأزرار والعمليات في الصفحة"), "pp_h2"))
        ah.addWidget(_lab(T("مباشر: يُحفظ فوراً. بموافقة المدير: يُرسل كطلب. ممنوع: يختفي الزر عنه."), "pp_sub", wrap=True)); av.addLayout(ah)
        for r in acts:
            av.addWidget(self._action_row(k, r, locked))
        v.addWidget(ac); v.addStretch()
        self.main.setWidget(w)
        for pr_k, pr in self.page_rows.items():
            pr.set_sel(pr_k == k)
        self.refresh()

    @staticmethod
    def _pad(w):
        f = QFrame(); f.setObjectName("pp_row"); h = QHBoxLayout(f); h.setContentsMargins(18, 12, 18, 12); h.addWidget(w); return f

    def _name(self, title, desc):
        tv = QVBoxLayout(); tv.setSpacing(2)
        tv.addWidget(_lab(T(title), "pp_h3", wrap=True))
        if desc:
            tv.addWidget(_lab(T(desc), "pp_sub", wrap=True))
        return tv

    def _field_row(self, f, locked):
        m = self.m
        fr = QFrame(); fr.setObjectName("pp_row"); h = QHBoxLayout(fr); h.setContentsMargins(18, 10, 18, 10); h.setSpacing(12)
        comp = f in FP.COMPUTED
        h.addLayout(self._name(FP.LABEL[f], FIELD_DESC.get(FP.GROUP[f], "") + ("" if not comp else " · " + T("للعرض فقط"))), 1)
        vis = Choice(VIS_OPTS, 74); vis.setFixedWidth(250); h.addWidget(vis)
        vis.picked.connect(lambda key, f=f: set_field(m, f, vis=key))
        holder = QWidget(); holder.setFixedWidth(EDIT_W); hl = QHBoxLayout(holder); hl.setContentsMargins(0, 0, 0, 0)
        ed = None
        if comp:
            note = _lab(T("للعرض فقط"), "pp_viewonly"); note.setAlignment(Qt.AlignCenter); hl.addWidget(note)
        else:
            ed = Choice(EDIT_OPTS); hl.addWidget(ed); ed.picked.connect(lambda key, f=f: set_field(m, f, vis="show", edit=key))
            hid = _lab(T("مخفية عنه، لا تظهر في الجدول ولا في الطباعة"), "pp_viewonly", wrap=True); hid.setAlignment(Qt.AlignCenter); hl.addWidget(hid)
            msk = _lab(T("تظهر له ••••، دون القيمة الفعلية"), "pp_viewonly", wrap=True); msk.setAlignment(Qt.AlignCenter); hl.addWidget(msk)
        h.addWidget(holder)

        def sync():
            vs, es = field_state(m, f)
            vis.set(vs); dis = locked or m.is_admin_role()
            vis.setEnabled(not dis)
            if ed is not None:
                ed.setVisible(vs == "show"); hid.setVisible(vs == "hide"); msk.setVisible(vs == "mask")
                ed.set(es); ed.setEnabled(not dis)
        self._syncers.append(sync)
        return fr

    def _action_row(self, k, r, locked):
        m = self.m
        fr = QFrame(); fr.setObjectName("pp_row"); h = QHBoxLayout(fr); h.setContentsMargins(18, 10, 18, 10); h.setSpacing(12)
        h.addLayout(self._name(r["label"], r["desc"]), 1)
        ch = Choice(MODE_OPTS); ch.setFixedWidth(EDIT_W); h.addWidget(ch)
        ch.picked.connect(lambda key, k=k, r=r: set_row_mode(m, k, r, key))
        if not r["op"]:
            ch.enable("approval", False, T(NO_APPROVAL))
        if r["kind"] == "op":
            ch.enable("denied", False, T("تتبع صلاحية «%s»") % T(perms.LABEL.get(r["base"], r["base"])))

        def sync():
            ch.set(row_mode(m, k, r))
            ch.setEnabled(not locked and not m.is_admin_role() and sec_on(m, k))
        self._syncers.append(sync)
        return fr

    # ---------- تحديث كل شي من الحالة
    def stats(self, k):
        if not sec_on(self.m, k):
            return False, 0, 0, len(actions_for(k))
        d = a = r = 0
        for row in actions_for(k):
            mode = row_mode(self.m, k, row)
            d, a, r = d + (mode == "direct"), a + (mode == "approval"), r + (mode == "denied")
        return True, d, a, r

    def refresh(self):
        m = self.m; locked = m.locked() or m.is_admin_role()
        per = {}
        for g, keys in self.groups:
            D = A = R = shown = 0
            for k in keys:
                s, d, a, r = per[k] = self.stats(k)
                shown += s; D += d; A += a; R += r
            self.menu_cards[g].set_stats(shown, D, A, R)
        for k, pr in self.page_rows.items():
            s, d, a, r = per.get(k) or self.stats(k)
            pr.set_state(s, d, a, bool(fields_for(k)))
            pr.sw.setEnabled(not locked)
        for f in self._syncers:
            f()


EDIT_W = 330
