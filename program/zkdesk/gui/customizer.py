"""100.39.0 — «تخصيص الواجهة»: لوحة عائمة فوق البرنامج نفسه (التعديل مباشر والشاشة ظاهرة تحتها)، «صانع البطاقات»،
ونافذة صلاحيات التخصيص للمدير. الشريط الرئيسي والقوائم ثابتة للجميع وليست ضمن الخيارات."""
import copy

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import (QButtonGroup, QCheckBox, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QPushButton, QScrollArea, QSpinBox, QStackedWidget,
                               QVBoxLayout, QWidget)

from .. import homecustom, uiprefs
from ..i18n import T
from . import pages, theme
from .empui import Switch
from .homecards import VizView

TABS = (("card", "البطاقة المحددة", ""), ("cards", "البطاقات", "cards"), ("sizes", "المسافات والخط", "fonts"),
        ("dock", "شريط الحالة", "dock"), ("lib", "المكتبة +", "library"), ("looks", "المظاهر", "layouts"))
PERIODS = ((0, "بدون تقليب"), (4, "كل 4 ثوانٍ"), (6, "كل 6 ثوانٍ"), (10, "كل 10 ثوانٍ"), (15, "كل 15 ثانية"), (30, "كل 30 ثانية"))
SIZE_NAMES = {"S": "صغير", "M": "وسط", "L": "كبير", "XL": "أكبر"}


def _dark():
    return bool(getattr(theme, "DARK", False))


def _qss():
    dk = _dark(); bg, ink, line, soft = ("#0F172A", "#F1F5F9", "#334155", "#1E293B") if dk else ("#FFFFFF", "#141B3A", "#E6DCC3", "#F6F1E3")
    return ("QFrame#czpanel{background:%(bg)s;border:2px solid #C99A2E;border-radius:20px}"
            "QFrame#czpanel QLabel{background:transparent;color:%(ink)s}"
            "QLabel#czhint{color:#8A8FA3;font-size:12px;font-weight:600}"
            "QLabel#czh{font-size:14px;font-weight:900}"
            "QPushButton#cztab{background:%(soft)s;color:%(ink)s;border:none;border-radius:11px;padding:6px 10px;font-weight:800;font-size:12.5px}"
            "QPushButton#cztab:checked{background:#141B3A;color:#F3D98B}"
            "QPushButton#czbtn{background:%(bg)s;color:%(ink)s;border:1.5px solid %(line)s;border-radius:11px;padding:6px 12px;font-weight:800;font-size:13px}"
            "QPushButton#czbtn:hover{border-color:#C99A2E}QPushButton#czbtn:checked{background:#141B3A;color:#F3D98B;border-color:#141B3A}"
            "QPushButton#czbtn:disabled{color:#94A3B8;border-color:%(soft)s}"
            "QPushButton#czgold{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none;border-radius:12px;padding:8px 18px;font-weight:900;font-size:14px}"
            "QFrame#czrow{background:%(soft)s;border-radius:12px}") % {"bg": bg, "ink": ink, "line": line, "soft": soft}


def _btn(text, name="czbtn", checkable=False):
    b = QPushButton(T(text)); b.setObjectName(name); b.setCursor(Qt.PointingHandCursor); b.setCheckable(checkable)
    return b


def _clear(lay):
    while lay.count():
        it = lay.takeAt(0); w = it.widget()
        if w is not None:
            w.setParent(None); w.deleteLater()
        elif it.layout() is not None:
            _clear(it.layout())


def card_title(prefs, key):
    for k, t, _r, _s in uiprefs.CARDS:
        if k == key:
            return T(t)
    for c in prefs.get("custom", []):
        if c["id"] == key:
            return str(c.get("title") or "")
    return key


# ---------------------------------------------------------------- اللوحة العائمة
class CustomizePanel(QFrame):
    """لوحة التعديل المباشر: تضغط بطاقة على الرئيسية فتتحدّد، وأي تغيير يظهر فوراً. «حفظ» يثبّت، «إلغاء» يرجّع كل شيء."""
    def __init__(self, win):
        super().__init__(win); self.win, self.repo, self.user = win, win.repo, win.user; self.setObjectName("czpanel")
        self.setProperty("royal_fixed", True); self.setStyleSheet(_qss()); self.setFixedWidth(400)
        self.orig = copy.deepcopy(uiprefs.load(self.repo, self.user)); self.p = copy.deepcopy(self.orig); self._drag = None
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(8)
        top = QHBoxLayout(); t = QLabel("✥  " + T("تخصيص الواجهة")); t.setStyleSheet("font-size:17px;font-weight:900"); top.addWidget(t, 1)
        x = _btn("✕"); x.setFixedSize(32, 32); x.clicked.connect(self.cancel); top.addWidget(x); v.addLayout(top)
        hint = QLabel(T("اضغط أي بطاقة على الشاشة لتحديدها · اسحبها وأفلتها على بطاقة بنفس الصف لتبديل مكانهما")); hint.setObjectName("czhint"); hint.setWordWrap(True); v.addWidget(hint)
        tg = QGridLayout(); tg.setSpacing(5); self.tabs = QButtonGroup(self); self.stack = QStackedWidget(); self.tab_keys = []
        for n, (key, title, need) in enumerate(TABS):
            b = _btn(title, "cztab", True); ok = not need or uiprefs.can(self.repo, self.user, need)
            if key == "card":
                ok = uiprefs.can(self.repo, self.user, "cards") or uiprefs.can(self.repo, self.user, "sizes")
            b.setEnabled(ok); b.setToolTip("" if ok else T("المدير لم يسمح بهذا الخيار"))
            self.tabs.addButton(b, n); tg.addWidget(b, n // 3, n % 3); self.tab_keys.append(key)
            host = QWidget(); lay = QVBoxLayout(host); lay.setContentsMargins(0, 4, 0, 0); lay.setSpacing(8)
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(host)
            sc.setStyleSheet("QScrollArea{background:transparent;border:none}QScrollArea>QWidget>QWidget{background:transparent}")
            self.stack.addWidget(sc); setattr(self, "l_" + key, lay)
        v.addLayout(tg); v.addWidget(self.stack, 1)
        self.tabs.idClicked.connect(self._tab)
        foot = QHBoxLayout(); foot.setSpacing(6)
        sv = _btn("حفظ", "czgold"); sv.clicked.connect(self.save); cn = _btn("إلغاء"); cn.clicked.connect(self.cancel)
        foot.addWidget(sv, 1); foot.addWidget(cn)
        if uiprefs.is_admin(self.user):
            df = _btn("افتراضي للجميع"); df.setToolTip(T("يحفظ هذا التخطيط تخطيطاً افتراضياً لكل من ليس له تخطيط خاص")); df.clicked.connect(lambda: self.save(True)); foot.addWidget(df)
        v.addLayout(foot)
        first = next((n for n in range(len(TABS)) if self.tabs.button(n).isEnabled()), 0)
        self.tabs.button(first).setChecked(True); self._tab(first)
        self.win.homebody.edit_mode(self._picked, self._swapped)

    # ---- موضع اللوحة وسحبها من رأسها
    def place(self):
        self.setFixedHeight(min(680, max(420, self.win.height() - 190)))
        x = 18 if self.win.layoutDirection() == Qt.RightToLeft else self.win.width() - self.width() - 18
        self.move(x, max(150, self.win.height() - self.height() - 46)); self.show(); self.raise_()

    def mousePressEvent(self, e):
        self._drag = e.globalPosition().toPoint() - self.pos() if e.position().y() < 46 else None

    def mouseMoveEvent(self, e):
        if self._drag is not None:
            q = e.globalPosition().toPoint() - self._drag
            self.move(QPoint(max(0, min(self.win.width() - self.width(), q.x())), max(0, min(self.win.height() - 60, q.y()))))

    def mouseReleaseEvent(self, e):
        self._drag = None

    # ---- تطبيق مباشر
    def _live(self, rebuild=True):
        self.p = uiprefs.normalize(self.p); self.win.apply_ui_prefs(self.p)
        if rebuild:
            self._tab(self.stack.currentIndex())

    def _picked(self, key):
        self.win.homebody.select(key)
        if self.tabs.button(0).isEnabled():
            self.tabs.button(0).setChecked(True); self._tab(0)

    def _swapped(self, row, a, b):
        if not uiprefs.can(self.repo, self.user, "cards"):
            return
        uiprefs.swap(self.p, row, a, b); self._live()

    def _tab(self, n):
        self.stack.setCurrentIndex(n); key = self.tab_keys[n]; lay = getattr(self, "l_" + key); _clear(lay)
        getattr(self, "_fill_" + key)(lay); lay.addStretch()

    def _h(self, lay, text):
        h = QLabel(T(text)); h.setObjectName("czh"); lay.addWidget(h)

    def _spec(self, key):
        return next((c for c in self.p["custom"] if c["id"] == key), None)

    def _card_state(self, key):
        return self._spec(key) or self.p["cards"].get(key) or {}

    # ---- البطاقة المحددة
    def _fill_card(self, lay):
        hb = self.win.homebody; key = hb.selected
        if not key:
            e = QLabel(T("لم تُحدَّد بطاقة بعد — اضغط على أي بطاقة بالشاشة الرئيسية.")); e.setObjectName("czhint"); e.setWordWrap(True); lay.addWidget(e); return
        st = self._card_state(key); row = hb.row_of(key)
        name = QLabel(card_title(self.p, key)); name.setStyleSheet("font-size:16px;font-weight:900;color:#B8892E"); lay.addWidget(name)
        can_c, can_s = uiprefs.can(self.repo, self.user, "cards"), uiprefs.can(self.repo, self.user, "sizes")
        if key == "duty":
            self._h(lay, "طريقة العرض"); hh = QHBoxLayout()
            for vk, vt in (("dept", "حسب الأقسام"), ("all", "كل الموظفين")):
                b = _btn(vt, checkable=True); b.setChecked(self.p["duty_view"] == vk); b.setEnabled(can_c)
                b.clicked.connect(lambda _=False, x=vk: self._set("duty_view", x)); hh.addWidget(b)
            lay.addLayout(hh); self._h(lay, "تقليب الصفحات")
            cb = QComboBox(); cb.setEnabled(can_c)
            for sec, tt in PERIODS:
                cb.addItem(T(tt), sec)
            cb.setCurrentIndex(max(0, cb.findData(self.p["duty_period"]))); cb.activated.connect(lambda _i: self._set("duty_period", cb.currentData(), False)); lay.addWidget(cb)
            n = QLabel(T("«المداومون الآن» بطاقة أساسية: تبقى ظاهرة دائماً وتأخذ المساحة المتبقية.")); n.setObjectName("czhint"); n.setWordWrap(True); lay.addWidget(n)
            return
        self._h(lay, "المقاس"); hh = QHBoxLayout()
        for sz in uiprefs.SIZES:
            b = _btn(SIZE_NAMES[sz], checkable=True); b.setChecked(st.get("size", "M") == sz); b.setEnabled(can_s)
            b.clicked.connect(lambda _=False, x=sz: self._card_set(key, "size", x)); hh.addWidget(b)
        lay.addLayout(hh)
        self._h(lay, "المكان بالصف"); hh = QHBoxLayout()
        for txt, step in (("→ قبل", -1), ("بعد ←", 1)):
            b = _btn(txt); b.setEnabled(can_c); b.clicked.connect(lambda _=False, s=step: (uiprefs.move(self.p, row, key, s), self._live())); hh.addWidget(b)
        lay.addLayout(hh)
        hh = QHBoxLayout(); lb = QLabel(T("إظهار البطاقة")); lb.setObjectName("czh"); hh.addWidget(lb, 1)
        sw = Switch(st.get("vis", True)); sw.setEnabled(can_c); sw.toggled.connect(lambda on: self._card_set(key, "vis", bool(on), False)); hh.addWidget(sw); lay.addLayout(hh)
        if self._spec(key) is not None and uiprefs.can(self.repo, self.user, "library"):
            hh = QHBoxLayout()
            if not self._spec(key).get("wkey"):
                ed = _btn("تعديل البطاقة"); ed.clicked.connect(lambda: self._builder(self._spec(key))); hh.addWidget(ed)
            rm = _btn("حذف البطاقة"); rm.clicked.connect(lambda: self._remove(key)); hh.addWidget(rm); lay.addLayout(hh)

    def _set(self, k, val, rebuild=True):
        self.p[k] = val; self._live(rebuild)

    def _card_set(self, key, field, val, rebuild=True):
        self._card_state(key)[field] = val; self._live(rebuild)

    def _remove(self, key):
        uiprefs.remove_custom(self.p, key); self.win.homebody.select(""); self._live()

    # ---- كل البطاقات
    def _fill_cards(self, lay):
        self._h(lay, "أظهر أو أخفِ أي بطاقة")
        rows = [(k, T(t)) for k, t, _r, _s in uiprefs.CARDS if k != "duty"] + [(c["id"], "★ " + str(c.get("title") or "")) for c in self.p["custom"]]
        for key, title in rows:
            f = QFrame(); f.setObjectName("czrow"); h = QHBoxLayout(f); h.setContentsMargins(12, 5, 8, 5)
            lb = QLabel(title); lb.setStyleSheet("font-weight:800;font-size:13.5px"); h.addWidget(lb, 1)
            sw = Switch(self._card_state(key).get("vis", True)); sw.toggled.connect(lambda on, k=key: self._card_set(k, "vis", bool(on), False)); h.addWidget(sw)
            lay.addWidget(f)
        n = QLabel(T("الصف الواحد يتّسع لعدد محدود (الصف السفلي 6، والعمود الجانبي 2 أو 3 حسب ارتفاع الشاشة) حتى تبقى الشاشة بلا تمرير.")); n.setObjectName("czhint"); n.setWordWrap(True); lay.addWidget(n)

    # ---- المسافات والخط
    def _fill_sizes(self, lay):
        self._h(lay, "المسافات بين البطاقات"); hh = QHBoxLayout()
        for k, t in (("compact", "متقاربة"), ("normal", "عادية"), ("comfort", "مريحة")):
            b = _btn(t, checkable=True); b.setChecked(self.p["density"] == k); b.clicked.connect(lambda _=False, x=k: self._set("density", x)); hh.addWidget(b)
        lay.addLayout(hh)
        self._h(lay, "حجم الخط والواجهة")
        n = QLabel(T("حجم الخط يُضبط للبرنامج كله من الإعدادات ← الأمان والقفل ← «حجم الخط والواجهة» (يُطبَّق عند إعادة الفتح).")); n.setObjectName("czhint"); n.setWordWrap(True); lay.addWidget(n)
        b = _btn("فتح إعداد حجم الخط"); b.clicked.connect(lambda: self._leave_to("prefs")); lay.addWidget(b)
        if uiprefs.can(self.repo, self.user, "colors"):
            self._h(lay, "الألوان والمظهر"); b2 = _btn("فتح المظهر والألوان"); b2.clicked.connect(lambda: self._leave_to("appearance")); lay.addWidget(b2)

    def _leave_to(self, section):
        if self.p != self.orig and not pages.ask(self, T("حفظ تغييرات التخطيط قبل الانتقال؟")):
            self.cancel()
        else:
            self.save()
        self.win.open_settings(section)

    # ---- شريط الحالة
    def _fill_dock(self, lay):
        self._h(lay, "عناصر شريط الحالة بأعلى الرئيسية")
        for key, title, _hint, _ic, _col in getattr(self.win, "STATUS", ()):
            if key not in getattr(self.win, "status_tiles", {}):
                continue
            f = QFrame(); f.setObjectName("czrow"); h = QHBoxLayout(f); h.setContentsMargins(12, 5, 8, 5)
            lb = QLabel(T(title)); lb.setStyleSheet("font-weight:800;font-size:13.5px"); h.addWidget(lb, 1)
            sw = Switch(self.p["dock"].get(key, True)); sw.toggled.connect(lambda on, k=key: self._dock(k, on)); h.addWidget(sw); lay.addWidget(f)
        n = QLabel(T("الشريط الرئيسي (الرئيسية والمجموعات) ثابت لكل المستخدمين ولا يدخل ضمن التخصيص.")); n.setObjectName("czhint"); n.setWordWrap(True); lay.addWidget(n)

    def _dock(self, key, on):
        self.p["dock"][key] = bool(on); self._live(False)

    # ---- المكتبة وصانع البطاقات
    def _fill_lib(self, lay):
        n = len(self.p["custom"]); self._h(lay, T("بطاقاتك المضافة: %d من %d") % (n, uiprefs.MAX_CUSTOM))
        mk = _btn("✚  صانع البطاقات — اصنع بطاقتك", "czgold"); mk.clicked.connect(lambda: self._builder(None)); lay.addWidget(mk)
        self._h(lay, "بطاقات جاهزة")
        for spec in homecustom.LIBRARY:
            f = QFrame(); f.setObjectName("czrow"); h = QHBoxLayout(f); h.setContentsMargins(12, 5, 8, 5)
            lb = QLabel("<b>%s</b><br><span style='color:%s;font-size:11.5px'>%s</span>" % (T(spec["title"]), theme.ink("#5F6479"), T(dict(homecustom.VIZ)[spec["viz"]]))); h.addWidget(lb, 1)
            b = _btn("إضافة"); b.clicked.connect(lambda _=False, s=spec: self._add(dict(s, title=T(s["title"])))); h.addWidget(b); lay.addWidget(f)

    def _add(self, spec):
        hb = self.win.homebody; row = spec.get("row", "bottom")
        shown = sum(1 for k in uiprefs.row_order(self.p, row) if self._card_state(k).get("vis", True))
        if shown >= hb.row_max(row):
            return pages.say(self, T("هذا الصف ممتلئ — أخفِ بطاقة منه أولاً أو ضع البطاقة بالمكان الآخر."), True, "تخصيص الواجهة")
        c = uiprefs.add_custom(self.p, homecustom.clean(spec))
        if c is None:
            return pages.say(self, T("وصلت الحد الأقصى للبطاقات المضافة (%d).") % uiprefs.MAX_CUSTOM, True, "تخصيص الواجهة")
        self._live(); hb.select(c["id"])

    def _builder(self, spec):
        d = CardBuilder(self.win, spec)
        if not d.exec():
            return
        if spec is None:
            return self._add(d.spec)
        spec.update(d.spec); self._live()

    # ---- المظاهر والتخطيطات المحفوظة
    def _fill_looks(self, lay):
        self._h(lay, "مظاهر جاهزة")
        for key, name, desc, _s in homecustom.LOOKS:
            f = QFrame(); f.setObjectName("czrow"); h = QHBoxLayout(f); h.setContentsMargins(12, 5, 8, 5)
            lb = QLabel("<b>%s</b><br><span style='color:%s;font-size:11.5px'>%s</span>" % (T(name), theme.ink("#5F6479"), T(desc))); h.addWidget(lb, 1)
            b = _btn("تطبيق"); b.clicked.connect(lambda _=False, k=key: self._look(k)); h.addWidget(b); lay.addWidget(f)
        self._h(lay, "تخطيطاتك المحفوظة"); hh = QHBoxLayout()
        self.lay_name = QLineEdit(); self.lay_name.setPlaceholderText(T("اسم التخطيط…")); self.lay_name.setMaxLength(40); hh.addWidget(self.lay_name, 1)
        b = _btn("حفظ الحالي"); b.clicked.connect(self._save_layout); hh.addWidget(b); lay.addLayout(hh)
        for name in self.p.get("layouts", {}):
            f = QFrame(); f.setObjectName("czrow"); h = QHBoxLayout(f); h.setContentsMargins(12, 5, 8, 5)
            lb = QLabel(name); lb.setStyleSheet("font-weight:800"); h.addWidget(lb, 1)
            a = _btn("تطبيق"); a.clicked.connect(lambda _=False, x=name: self._use_layout(x)); h.addWidget(a)
            r = _btn("حذف"); r.clicked.connect(lambda _=False, x=name: (uiprefs.drop_layout(self.p, x), self._live())); h.addWidget(r); lay.addWidget(f)

    def _look(self, key):
        self.p = homecustom.apply_look(self.p, key); self._live()

    def _save_layout(self):
        name = self.lay_name.text().strip()
        if not name:
            return pages.say(self, T("اكتب اسماً للتخطيط أولاً."), True, "تخصيص الواجهة")
        if name not in self.p.get("layouts", {}) and len(self.p.get("layouts", {})) >= 8:
            return pages.say(self, T("الحد 8 تخطيطات محفوظة — احذف واحداً أولاً."), True, "تخصيص الواجهة")
        uiprefs.save_layout(self.p, name); self._live()

    def _use_layout(self, name):
        self.p = uiprefs.use_layout(self.p, name); self._live()

    # ---- إنهاء
    def _close(self):
        self.win.homebody.edit_mode(None); self.win._customizer = None; self.hide(); self.setParent(None); self.deleteLater()

    def save(self, as_default=False):
        uiprefs.save(self.repo, self.user, self.p)
        if as_default:
            uiprefs.save(self.repo, self.user, self.p, as_default=True)
        self.win.apply_ui_prefs(); self._close()

    def cancel(self):
        self.win.apply_ui_prefs(self.orig); self._close()


def open_panel(win):
    old = getattr(win, "_customizer", None)
    if old is not None:
        old.place(); return old
    win._customizer = p = CustomizePanel(win); p.place()
    return p


# ---------------------------------------------------------------- صانع البطاقات (6 خطوات)
class CardBuilder(QDialog):
    STEPS = ("مصدر البيانات", "شكل العرض", "التصفية والتجميع", "المقاس والمكان", "اللون والتنبيه", "الاسم والتحديث")

    def __init__(self, win, spec=None):
        super().__init__(win); self.win = win; self.spec = homecustom.clean(spec or {"source": "in", "viz": "number"})
        self.spec.setdefault("size", "M"); self.spec.setdefault("row", "bottom"); self.spec.setdefault("vis", True)
        self.setWindowTitle(T("صانع البطاقات")); self.setMinimumSize(880, 560); self.setStyleSheet(_qss().replace("QFrame#czpanel", "QDialog"))
        root = QHBoxLayout(self); root.setContentsMargins(18, 16, 18, 16); root.setSpacing(16)
        left = QVBoxLayout(); root.addLayout(left, 3)
        self.head = QLabel(); self.head.setStyleSheet("font-size:18px;font-weight:900"); left.addWidget(self.head)
        self.dots = QLabel(); self.dots.setStyleSheet("color:#C99A2E;font-size:13px;font-weight:900"); left.addWidget(self.dots)
        self.stack = QStackedWidget(); left.addWidget(self.stack, 1)
        for fn in (self._s_source, self._s_viz, self._s_filter, self._s_size, self._s_look, self._s_name):
            w = QWidget(); fn(QVBoxLayout(w)); self.stack.addWidget(w)
        nav = QHBoxLayout(); self.b_back = _btn("السابق"); self.b_next = _btn("التالي", "czgold"); cn = _btn("إلغاء")
        self.b_back.clicked.connect(lambda: self._go(-1)); self.b_next.clicked.connect(lambda: self._go(1)); cn.clicked.connect(self.reject)
        nav.addWidget(cn); nav.addStretch(); nav.addWidget(self.b_back); nav.addWidget(self.b_next); left.addLayout(nav)
        # معاينة حيّة ببيانات الرئيسية الحالية
        pv = QFrame(); pv.setObjectName("czrow"); pl = QVBoxLayout(pv); pl.setContentsMargins(14, 12, 14, 12)
        t = QLabel(T("معاينة حيّة")); t.setObjectName("czhint"); pl.addWidget(t)
        self.pv_title = QLabel(); self.pv_title.setStyleSheet("font-size:15px;font-weight:900"); pl.addWidget(self.pv_title)
        self.pv = VizView(); self.pv.setMinimumSize(260, 220); pl.addWidget(self.pv, 1); root.addWidget(pv, 2)
        self._go(0)

    def _group(self, lay, options, field, cols=3):
        g = QGridLayout(); g.setSpacing(6); grp = QButtonGroup(self)
        for n, (k, t) in enumerate(options):
            b = _btn(t, checkable=True); b.setChecked(self.spec.get(field) == k); b.setMinimumHeight(40); grp.addButton(b); g.addWidget(b, n // cols, n % cols)
            b.clicked.connect(lambda _=False, x=k: self._put(field, x))
        lay.addLayout(g); lay.addStretch()

    def _put(self, field, val):
        self.spec[field] = val; self._preview()

    def _s_source(self, lay):
        self._group(lay, [(k, t) for k, t, _i in homecustom.SOURCES], "source")

    def _s_viz(self, lay):
        self._group(lay, homecustom.VIZ, "viz")

    def _s_filter(self, lay):
        lay.addWidget(QLabel(T("قسم محدّد (اختياري)")))
        cb = QComboBox(); cb.addItem(T("كل الأقسام"), "")
        data = getattr(self.win.homebody, "_data", None)
        for d in sorted({str(i.get("dept") or "") for i in (data[1] if data else [])} - {""}):
            cb.addItem(d, d)
        cb.setCurrentIndex(max(0, cb.findData(self.spec.get("dept", "")))); cb.activated.connect(lambda _i: self._put("dept", cb.currentData())); lay.addWidget(cb)
        lay.addWidget(QLabel(T("التجميع"))); self._group(lay, homecustom.GROUPS, "group", 2)

    def _s_size(self, lay):
        lay.addWidget(QLabel(T("المقاس"))); self._group(lay, [(s, SIZE_NAMES[s]) for s in uiprefs.SIZES], "size", 4)
        lay.addWidget(QLabel(T("المكان"))); self._group(lay, (("bottom", "الصف السفلي"), ("side", "العمود الجانبي")), "row", 2)

    def _s_look(self, lay):
        lay.addWidget(QLabel(T("اللون"))); h = QHBoxLayout(); grp = QButtonGroup(self)
        for c in homecustom.COLORS:
            b = QPushButton(); b.setCheckable(True); b.setFixedSize(40, 40); b.setCursor(Qt.PointingHandCursor); b.setChecked(self.spec["color"] == c)
            b.setStyleSheet("QPushButton{background:%s;border-radius:20px;border:3px solid transparent}QPushButton:checked{border:3px solid #F3D98B}" % c)
            b.clicked.connect(lambda _=False, x=c: self._put("color", x)); grp.addButton(b); h.addWidget(b)
        h.addStretch(); lay.addLayout(h)
        lay.addWidget(QLabel(T("حدّ التنبيه: تتحوّل البطاقة للأحمر إذا وصل الرقم إليه (0 = بدون)")))
        sp = QSpinBox(); sp.setRange(0, 9999); sp.setValue(int(self.spec.get("threshold") or 0)); sp.valueChanged.connect(lambda x: self._put("threshold", int(x))); lay.addWidget(sp); lay.addStretch()

    def _s_name(self, lay):
        lay.addWidget(QLabel(T("اسم البطاقة")))
        self.name = QLineEdit(self.spec.get("title", "")); self.name.setMaxLength(40); self.name.textChanged.connect(lambda x: self._put("title", x)); lay.addWidget(self.name)
        lay.addWidget(QLabel(T("تكرار التحديث"))); self._group(lay, homecustom.REFRESH, "refresh", 3)

    def _preview(self):
        s = homecustom.clean(self.spec); data = getattr(self.win.homebody, "_data", None) or ({}, [])
        self.pv_title.setText(s["title"]); self.pv.set(s["viz"], s["color"], homecustom.compute(s, data[1], data[0]))

    def _go(self, step):
        n = self.stack.currentIndex() + step
        if n >= self.stack.count():
            keep = {k: self.spec.get(k) for k in ("size", "row", "vis", "id") if self.spec.get(k) is not None}
            if not str(self.spec.get("title") or "").strip():
                self.spec.pop("title", None)
            self.spec = homecustom.clean(self.spec); self.spec.update(keep)
            return self.accept()
        n = max(0, n); self.stack.setCurrentIndex(n)
        self.head.setText("%d. %s" % (n + 1, T(self.STEPS[n]))); self.dots.setText("  ".join("●" if k <= n else "○" for k in range(len(self.STEPS))))
        self.b_back.setEnabled(n > 0); self.b_next.setText(T("إضافة البطاقة") if n == self.stack.count() - 1 else T("التالي")); self._preview()


# ---------------------------------------------------------------- صلاحيات التخصيص (للمدير)
class UiPermDialog(QDialog):
    """المدير يحدّد لكل مستخدم: هل يخصّص واجهته، وبأي مستوى، مع قفل ونسخ تخطيط وإرجاع لتخطيط المدير."""
    def __init__(self, win):
        super().__init__(win); self.win, self.repo = win, win.repo; self.setWindowTitle(T("صلاحيات تخصيص الواجهة")); self.setMinimumSize(820, 540)
        self.setStyleSheet(_qss().replace("QFrame#czpanel", "QDialog"))
        root = QHBoxLayout(self); root.setContentsMargins(16, 16, 16, 16); root.setSpacing(14)
        self.users = QListWidget(); self.users.setFixedWidth(250); root.addWidget(self.users)
        self.users.setStyleSheet("QListWidget{border:1.5px solid #E6DCC3;border-radius:14px;padding:6px;outline:0;font-size:14px;font-weight:800}"
                                 "QListWidget::item{padding:9px 10px;border-radius:10px}QListWidget::item:selected{background:#141B3A;color:#F3D98B}")
        for u in self.repo.users():
            if uiprefs.is_admin(u):
                continue
            it = QListWidgetItem(u.get("full_name") or u.get("username") or ""); it.setData(Qt.UserRole, int(u["id"])); self.users.addItem(it)
        v = QVBoxLayout(); root.addLayout(v, 1)
        self.who = QLabel(""); self.who.setStyleSheet("font-size:17px;font-weight:900"); v.addWidget(self.who)
        lh = QLabel(T("مستوى السماح")); lh.setObjectName("czh"); v.addWidget(lh)
        self.levels = QButtonGroup(self); self.level_btn = {}; lr = QHBoxLayout(); lr.setSpacing(6)
        for k, t, d in uiprefs.LEVELS:
            r = _btn(t, checkable=True); r.setMinimumHeight(40); r.setToolTip(T(d)); self.levels.addButton(r); self.level_btn[k] = r; lr.addWidget(r, 1); r.toggled.connect(self._sync)
        v.addLayout(lr)
        self.level_hint = QLabel(""); self.level_hint.setObjectName("czhint"); v.addWidget(self.level_hint)
        ah = QLabel(T("المسموح بالتفصيل (للمستوى «مخصّص»)")); ah.setObjectName("czh"); v.addWidget(ah)
        self.allow = {}
        g = QGridLayout()
        for n, (k, t) in enumerate(uiprefs.ALLOW):
            c = QCheckBox(T(t)); self.allow[k] = c; g.addWidget(c, n // 2, n % 2)
        v.addLayout(g)
        self.lock = QCheckBox(T("قفل التخطيط مؤقتاً (يرى تخطيطه ولا يغيّره)")); v.addWidget(self.lock)
        hh = QHBoxLayout(); cp = _btn("نسخ تخطيطي له"); cp.clicked.connect(self._copy); rs = _btn("رجّعه لتخطيط المدير"); rs.clicked.connect(self._reset)
        hh.addWidget(cp); hh.addWidget(rs); hh.addStretch(); v.addLayout(hh); v.addStretch()
        note = QLabel(T("الشريط الرئيسي والقوائم ثابتة للجميع. من مستواه «ممنوع» يرى التخطيط الافتراضي الذي تحفظه أنت بزر «افتراضي للجميع».")); note.setObjectName("czhint"); note.setWordWrap(True); v.addWidget(note)
        bh = QHBoxLayout(); bh.addStretch(); sv = _btn("حفظ", "czgold"); sv.clicked.connect(self._save); cl = _btn("إغلاق"); cl.clicked.connect(self.accept); bh.addWidget(sv); bh.addWidget(cl); v.addLayout(bh)
        self.users.currentRowChanged.connect(self._load)
        if self.users.count():
            self.users.setCurrentRow(0)
        else:
            self.who.setText(T("لا يوجد مستخدمون غير المدير بعد."))

    def _uid(self):
        it = self.users.currentItem()
        return it.data(Qt.UserRole) if it else 0

    def _sync(self, *_):
        on = self.level_btn["custom"].isChecked()
        for c in self.allow.values():
            c.setEnabled(on)
        self.level_hint.setText(next((T(d) for k, _t, d in uiprefs.LEVELS if self.level_btn[k].isChecked()), ""))

    def _load(self, *_):
        uid = self._uid()
        if not uid:
            return
        p = uiprefs.perm(self.repo, uid); self.who.setText(self.users.currentItem().text())
        self.level_btn[p["level"]].setChecked(True); self.lock.setChecked(p["locked"])
        for k, c in self.allow.items():
            c.setChecked(k in p["allow"])
        self._sync()

    def _save(self):
        uid = self._uid()
        if not uid:
            return
        lvl = next(k for k, r in self.level_btn.items() if r.isChecked())
        uiprefs.set_perm(self.repo, uid, lvl, [k for k, c in self.allow.items() if c.isChecked()], self.lock.isChecked())
        pages.say(self, T("تم حفظ صلاحية التخصيص."), False, "صلاحيات")

    def _copy(self):
        uid = self._uid()
        if uid and pages.ask(self, T("نسخ تخطيطك الحالي إلى هذا المستخدم؟ تخطيطه الحالي سيُستبدل.")):
            uiprefs.copy_to(self.repo, self.win.user, uid); pages.say(self, T("تم نسخ التخطيط."), False, "صلاحيات")

    def _reset(self):
        uid = self._uid()
        if uid and pages.ask(self, T("إرجاع هذا المستخدم لتخطيط المدير الافتراضي؟")):
            uiprefs.reset(self.repo, {"id": uid}); pages.say(self, T("رجع لتخطيط المدير."), False, "صلاحيات")
