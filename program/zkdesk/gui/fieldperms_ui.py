"""100.41.0: جدول «الأعمدة والحقول» — لكل حقل حسّاس أربع درجات (مخفي / مقنّع •••• / عرض / تعديل)،
أدوار جاهزة (محاسب، موارد بشرية، مدير قسم، مشرف) و«نسخ من مستخدم». بيُستعمل بنافذة المستخدم وبحقول تقارير تيليجرام."""
from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QPushButton, QRadioButton,
                               QScrollArea, QVBoxLayout, QWidget)

from .. import fieldperms as FP
from ..i18n import T
from . import theme

GOLD, GOLD_BG, INK = "#8A6A1E", "#FBF3DC", "#0F172A"


_MARKS = {}


def _mark_pix(st):
    if st not in _MARKS:
        name, col = (("ban", "#DC2626"), ("lock", "#D97706"), ("check", "#16A34A"))[st]
        _MARKS[st] = theme.icon(name, col).pixmap(20, 20)
    return _MARKS[st]


class FieldGrid(QWidget):
    """levels: الدرجات الحالية · base: الافتراضي (من الصلاحيات العامة) · touched: الحقول اللي إلها إعداد خاص.
    channel=True: قناة تقارير (تيليجرام) — بلا «تعديل»."""
    changed = Signal()

    def __init__(self, levels=None, base=None, touched=(), users=None, channel=False, owner=""):
        super().__init__()
        self.channel, self.owner = channel, owner
        self.base = dict(base or {k: FP._cap(k, FP.EDIT) for k in FP.KEYS})
        self.vals = dict(self.base); self.vals.update(levels or {})
        self.touched = set(touched)
        self._groups, self.marks, self._gw = {}, {}, None
        v = QVBoxLayout(self); v.setContentsMargins(6, 8, 6, 6); v.setSpacing(8)
        intro = QLabel(T("لكل حقل: «مخفي» ما بيطلع بالشاشة ولا بالتقارير ولا بالتصدير ولا بالجوال، «مقنّع» بيطلع ••••، «عرض» قراءة بس، «تعديل» كامل."))
        intro.setWordWrap(True); intro.setStyleSheet("color:#475569;font-weight:700"); v.addWidget(intro)
        top = QHBoxLayout(); top.setSpacing(6)
        lab = QLabel(T("دور جاهز:")); lab.setStyleSheet("font-weight:900;color:%s" % GOLD); top.addWidget(lab)
        self.preset_btns = {}
        for key, (name, _) in FP.PRESETS.items():
            b = QPushButton(T(name)); b.setCursor(Qt.PointingHandCursor); b.setObjectName("seg")
            b.clicked.connect(lambda _=False, k=key: self.apply_preset(k)); top.addWidget(b); self.preset_btns[key] = b
        rb = QPushButton(T("الافتراضي")); rb.setObjectName("seg"); rb.setCursor(Qt.PointingHandCursor); rb.setToolTip(T("حسب الصلاحيات العامة (نفس السلوك القديم)"))
        rb.clicked.connect(self.reset); top.addWidget(rb)
        top.addStretch()
        self.copy_from = QComboBox(); self.copy_from.setMinimumWidth(150); self._users = []
        for u in users or []:
            if str(u.get("username", "")) == str(owner):
                continue
            self._users.append(u); self.copy_from.addItem(u.get("full_name") or u.get("username"), len(self._users) - 1)
        cb = QPushButton(T("نسخ من مستخدم")); cb.setIcon(theme.icon("customers", "#8A6A1E")); cb.setCursor(Qt.PointingHandCursor); cb.clicked.connect(self.copy_user)
        cb.setEnabled(bool(self._users)); self.copy_from.setEnabled(bool(self._users)); self.copy_btn = cb
        if not channel:
            top.addWidget(self.copy_from); top.addWidget(cb)
        v.addLayout(top)
        # 100.41.0 فحص الواجهة: جدول الحقول (500+ خانة) بينبني أول ما التبويب يبيّن، مش مع فتح نافذة المستخدم (كان ~200ms زيادة)
        self._sc = QScrollArea(); self._sc.setWidgetResizable(True); self._sc.setFrameShape(QScrollArea.NoFrame); v.addWidget(self._sc, 1)
        self.chip = QLabel(); self.chip.setWordWrap(True)
        self.chip.setStyleSheet("background:#FEF3C7;color:#92400E;border-radius:12px;padding:8px 12px;font-weight:800")
        v.addWidget(self.chip)
        self._sync()

    @property
    def groups(self):
        if self._gw is None:
            self._build()
        return self._groups

    def showEvent(self, e):
        if self._gw is None:
            self._build()
        super().showEvent(e)

    def _build(self):
        channel = self.channel
        gw = QWidget(); gw.setObjectName("fpgrid"); self._gw = gw
        gw.setStyleSheet("QWidget#fpgrid QRadioButton::indicator{width:16px;height:16px;border-radius:10px;border:2px solid #94A3B8;background:#FFFFFF}"
                         "QWidget#fpgrid QRadioButton::indicator:checked{width:10px;height:10px;border:5px solid #C99A2E;background:#FFFFFF}"   # دائرة (كانت مربّع مدوّر)
                         "QWidget#fpgrid QRadioButton::indicator:disabled{border:2px dashed #CBD5E1;background:#F1F5F9}"
                         # 100.41.0 فحص الواجهة: ستايل واحد للجدول بدل ستايل لكل خانة (فتح نافذة المستخدم كان أبطأ بـ200ms)
                         "QLabel#fphead{background:%s;color:%s;font-weight:900;padding:8px 6px}"
                         "QLabel#fpname{font-weight:800;padding:5px 4px;border-bottom:1px solid #EEF2F7}"
                         "QWidget#fpcell{border-bottom:1px solid #EEF2F7}" % (GOLD_BG, GOLD))
        g = QGridLayout(gw); g.setHorizontalSpacing(4); g.setVerticalSpacing(0); g.setContentsMargins(0, 0, 0, 0)
        heads = [T("الحقل")] + [T(n.split(" ")[0]) for _, n in FP.LEVELS] + [T("بالتقارير والتصدير")]
        for c, h in enumerate(heads):
            l = QLabel(h); l.setObjectName("fphead")
            l.setAlignment(Qt.AlignCenter if c else (Qt.AlignVCenter | Qt.AlignLeading)); g.addWidget(l, 0, c)
        for r, k in enumerate(FP.KEYS, 1):
            name = QLabel(T(FP.LABEL[k])); name.setObjectName("fpname"); g.addWidget(name, r, 0)
            grp = QButtonGroup(self); grp.setExclusive(True); self._groups[k] = grp
            for c, (lvl, _) in enumerate(FP.LEVELS, 1):
                rb_ = QRadioButton(); rb_.setCursor(Qt.PointingHandCursor); grp.addButton(rb_, lvl)
                rb_.setToolTip("%s — %s" % (T(FP.LABEL[k]), T(FP.LEVEL_NAME[lvl])))
                if lvl == FP.EDIT and (k in FP.COMPUTED or channel):
                    rb_.setEnabled(False); rb_.setToolTip(T("نتيجة حساب — ما في تعديل") if not channel else T("التقارير للقراءة بس"))
                cell = QWidget(); cell.setObjectName("fpcell"); cell.setAttribute(Qt.WA_StyledBackground, True); cl = QHBoxLayout(cell); cl.setContentsMargins(0, 0, 0, 0); cl.addStretch(); cl.addWidget(rb_); cl.addStretch()
                g.addWidget(cell, r, c)
            mk = QLabel(); mk.setAlignment(Qt.AlignCenter); mk.setMinimumWidth(110); self.marks[k] = mk; g.addWidget(mk, r, len(heads) - 1)
            grp.idClicked.connect(lambda lvl, key=k: self._pick(key, lvl))
        g.setColumnStretch(0, 1)
        self._sc.setWidget(gw)
        self._sync()

    # ---------- القيم
    def _pick(self, key, lvl):
        self.vals[key] = FP._cap(key, lvl) if not self.channel else min(lvl, FP.VIEW)
        self.touched.add(key); self._sync(); self.changed.emit()

    def _sync(self):
        for k, grp in self._groups.items():
            lvl = self.vals.get(k, FP.EDIT)
            if self.channel:
                lvl = min(lvl, FP.VIEW)
            b = grp.button(lvl)
            if b is not None and not b.isChecked():
                grp.blockSignals(True); b.setChecked(True); grp.blockSignals(False)
            mk = self.marks[k]; st = 2 if lvl >= FP.VIEW else (1 if lvl == FP.MASK else 0)
            if mk.property("st") != st:                       # الأيقونة بتنرسم بس لما تتغيّر
                mk.setProperty("st", st); mk.setPixmap(_mark_pix(st))
                mk.setToolTip((T("ما بيطلع أبداً"), T("بيطلع ••••"), T("بيطلع بالقيمة الحقيقية"))[st])
        txt = FP.summary(self.levels())
        who = self.owner or T("هالمستخدم")
        self.chip.setText(("%s — %s" % (who, txt)) if txt else T("كل الحقول ظاهرة بقيمتها الحقيقية."))

    def levels(self):
        return {k: (min(v, FP.VIEW) if self.channel else FP._cap(k, v)) for k, v in self.vals.items()}

    def set_base(self, base):
        """الصلاحيات العامة تغيّرت بالنافذة: الحقول اللي ما إلها إعداد خاص بتلحق الافتراضي الجديد."""
        self.base = dict(base)
        for k in FP.KEYS:
            if k not in self.touched:
                self.vals[k] = self.base[k]
        self._sync()

    def set_all(self, lv, touch=True):
        for k in FP.KEYS:
            self.vals[k] = FP._cap(k, lv.get(k, FP.EDIT))
        if touch:
            self.touched = set(FP.KEYS)
        self._sync(); self.changed.emit()

    def apply_preset(self, key):
        self.set_all(FP.PRESETS[key][1])

    def reset(self):
        self.touched = set(); self.vals = dict(self.base); self._sync(); self.changed.emit()

    def copy_user(self):
        i = self.copy_from.currentData()
        if i is None or not (0 <= int(i) < len(self._users)):
            return
        lv = FP.levels(self._users[int(i)])
        self.set_all(lv if lv is not None else {k: FP.EDIT for k in FP.KEYS})


class ChannelDialog(QDialog):
    """حقول تقارير تيليجرام: البوت بيبعت لمجموعة مش لمستخدم، فإلها إعداد لحالها (الافتراضي = كل شي ظاهر)."""
    def __init__(self, parent, repo):
        super().__init__(parent); self.repo = repo
        self.setWindowTitle(T("حقول تقارير تيليجرام"))
        from PySide6.QtWidgets import QApplication
        self.setLayoutDirection(QApplication.layoutDirection())      # 100.41.0 فحص الواجهة: بالإنجليزي من اليسار (كانت مقلوبة)
        from .pages import dialog_header, fit_window
        fit_window(self, 860, 700, margin=24, min_w=0, min_h=0)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 12)
        v.addWidget(dialog_header(T("حقول تقارير تيليجرام"), "shield", "#C99A2E", "#8A6A1E", T("شو بيطلع برسائل البوت (كشف الرواتب وبطاقة الموظف)")))
        cur = FP.channel(repo)
        self.grid = FieldGrid(cur or {k: FP.VIEW for k in FP.KEYS}, {k: FP.VIEW for k in FP.KEYS}, channel=True, owner=T("تقارير تيليجرام"))
        v.addWidget(self.grid, 1)
        row = QHBoxLayout(); row.setContentsMargins(14, 0, 14, 0)
        sv = QPushButton(T("حفظ")); sv.setObjectName("savebtn"); sv.clicked.connect(self.save)
        cn = QPushButton(T("إلغاء")); cn.setObjectName("cancelbtn"); cn.clicked.connect(self.reject)
        row.addWidget(sv); row.addWidget(cn); row.addStretch(); v.addLayout(row)

    def save(self):
        FP.set_channel(self.repo, self.grid.levels())
        self.accept()
