# -*- coding: utf-8 -*-
"""100.35.0 — مركز الإعدادات الجديد (التصاميم ٨ و٢٣): شريط كحلي فيه بحث، قائمة جانبية بأيقونات وشرح وعدّاد «المفعّل/الكل»،
بطاقات أرقام سريعة، وكل إعداد ببطاقة فيها مفتاح تشغيل/إطفاء واضح ✓ وحالته مكتوبة «مفعّل/مطفي»، وشريط «عندك تغييرات مش محفوظة»."""
import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtGui import QFont, QFontMetrics
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QScrollArea, QSizePolicy, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from ..i18n import T
from . import theme
from .empui import Switch

# (المفتاح، أيقونة خطية من design2، العنوان، الشرح، جديد؟)
# 100.41.0: الأقسام مرتّبة بأربع مجموعات (عام، العمل، الأمان، النظام) — رأس كل مجموعة فوق أول قسم فيها.
# 100.53.0: الإعدادات العامة للبرنامج فقط. إعدادات كل قسم صارت جوّا قسمها («الرواتب ‹ إعدادات الرواتب»،
# «الحضور ‹ إعدادات الحضور»، «الأجهزة ‹ إعدادات الأجهزة»)، وصفحات الشغل اليومي بمكانها بالقائمة — بلا تكرار.
SECTIONS = (("overview", "home", "نظرة عامة", "حالة البرنامج وأهم الإعدادات", False),
            ("customize", "grid", "تخصيص الواجهة", "رتّب الشاشة وأضف بطاقات", False),
            ("home", "home", "الشاشة الرئيسية", "المداومون الآن وطريقة عرضهم", False),
            ("appearance", "sun", "المظهر والألوان", "نهاري، ليلي، التصاميم", False),
            ("region", "globe", "اللغة والمنطقة", "اللغة، الوقت، الصفحة الأولى", False),
            ("alerts", "bell", "الإشعارات والأصوات", "الصوت، التذكير، التأخير", False),
            ("company", "building", "الشركة والهوية", "الاسم، الشعار، العنوان", False),
            ("print", "report", "الطباعة وشكل التقارير", "القوالب والترويسة والألوان", False),
            ("reports", "chart", "التقارير", "الأعمدة، من يطّلع، الإرسال التلقائي", False),
            ("prefs", "lock", "التشغيل والقفل", "صفحة البداية، القفل، الإغلاق", False),
            ("about", "flag", "عن البرنامج", "الإصدار ورقم الجهاز", False))
# المجموعة: (العنوان، أول قسم فيها). الأقسام بعده لحد أول قسم بالمجموعة اللي بعدها تابعة إلها.
GROUPS = (("عام", "overview"), ("الشركة والتقارير", "company"), ("البرنامج", "prefs"))
NAV_H, HEAD_H = 44, 30


def group_of(key):
    keys = [k[0] for k in SECTIONS]; i = keys.index(key); out = GROUPS[0][0]
    for g, first in GROUPS:
        if keys.index(first) <= i:
            out = g
    return out

# 100.41.0: كلمات بحث إضافية — صفحة «الشاشة الرئيسية» (إعداد المداومين) ما فيها بطاقات بحث، وصلاحيات الحقول جوّا «المستخدمون»
SEARCH_KW = {"home": "المداومون الآن، طريقة العرض، التقليب، بطاقة الموظف"}
LINK_KW = {"users": "صلاحيات الحقول الحسّاسة: مخفي، مقنّع، عرض، تعديل، وحقول تقارير تيليجرام",
           "changes": "التراجع عن تعديل، قبل وبعد، سبب التعديل"}

HDR_SUB = {"finance": "كل قواعد الرواتب والعملة والسلف والاعتمادات بمكان واحد",
           "reports": "شكل كل تقرير وأعمدته ومن يطّلع عليه وإرساله التلقائي"}
LINKS = {}                     # 100.53.0: ما في بطاقات بتطلّعك برّا الإعدادات — كل قسم بيفتح بمكانه
# مفاتيح الإعدادات التي تُصدَّر/تُستورد (تفضيلات وواجهة فقط — لا كلمات سر ولا مفاتيح ولا تراخيص)
EXPORT_PREFIXES = ("start_page", "idle_min", "bg_anim", "confirm_exit", "currency_symbol", "clock_12h", "auto_backup", "alert_", "notif_",
                   "ui_prefs_", "ui_perm_", "live_warn_pct", "live_forgot_hours", "live_under_hours", "live_month_limit")


def _flat(t):
    out = []
    for x in t:
        out.extend(_flat(x) if isinstance(x, tuple) else [x])
    return out


def _dark():
    return bool(getattr(theme, "DARK", False))


# ---------------------------------------------------------------- بطاقة إعداد واحد
from .design2 import emo_set  # noqa: E402


class SetCard(QFrame):
    """أيقونة + عنوان + شرح، وعلى الطرف الثاني (أداة اختيارية) + «مفعّل/مطفي» + المفتاح. لونها أخضر فاتح لما يكون الإعداد شغّال."""
    def __init__(self, emoji, title, sub, switch=None, extra=None):
        super().__init__(); self.setObjectName("setcard"); self.sw = switch; self.title_, self.sub_ = T(title), T(sub)
        h = QHBoxLayout(self); h.setContentsMargins(16, 12, 16, 12); h.setSpacing(12)
        ic = QLabel(); emo_set(ic, emoji, 22, "#1E3A8A"); ic.setFixedSize(44, 44); ic.setAlignment(Qt.AlignCenter); ic.setObjectName("setic")
        h.addWidget(ic)
        tv = QVBoxLayout(); tv.setSpacing(2)
        t = QLabel(self.title_); t.setObjectName("settitle"); s = QLabel(self.sub_); s.setObjectName("setsub"); s.setWordWrap(True)
        tv.addWidget(t); tv.addWidget(s); h.addLayout(tv, 1)
        if extra is not None:
            h.addWidget(extra)
        self.state = QLabel(); self.state.setObjectName("setstate"); self.state.setAlignment(Qt.AlignCenter); self.state.setMinimumWidth(58)
        if switch is not None:
            h.addWidget(self.state); h.addWidget(switch); switch.toggled.connect(self._paint)
        else:
            self.state.hide()
        self._paint()

    def _paint(self, *_):
        on = self.sw is None or self.sw.isChecked()
        dk = _dark()
        bg, bd = (("rgba(34,197,94,22)", "rgba(34,197,94,90)") if on and self.sw is not None else
                  (("rgba(255,255,255,22)", "rgba(255,255,255,60)") if dk else ("#FFFFFF", "#E2E8F0")))
        if not dk and on and self.sw is not None:
            bg, bd = "#F0FDF4", "#BBF7D0"
        fg, sub = ("#F1F5F9", "#94A3B8") if dk else ("#0F172A", "#64748B")
        self.setStyleSheet("QFrame#setcard{background:%s;border:1px solid %s;border-radius:18px}"
                           "QLabel#settitle{font-size:15px;font-weight:900;color:%s;background:transparent}"
                           "QLabel#setsub{font-size:12px;font-weight:700;color:%s;background:transparent}"
                           "QLabel#setic{font-size:22px;border-radius:13px;background:%s}" % (bg, bd, fg, sub, "rgba(255,255,255,14)" if dk else "#F1F5F9"))
        if self.sw is not None:
            self.state.setText(T("مفعّل") if on else T("معطّل"))
            self.state.setStyleSheet("border-radius:10px;padding:3px 10px;font-weight:900;font-size:12px;%s" %
                                     ("background:#DCFCE7;color:#15803D" if on else "background:#F1F5F9;color:#64748B"))

    def matches(self, q):
        return not q or q in self.title_.casefold() or q in self.sub_.casefold()


def _section_title(text):
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(4, 10, 4, 2)
    lb = QLabel(T(text)); lb.setStyleSheet("color:#A14A08;font-weight:900;font-size:14px;background:transparent"); h.addWidget(lb)   # 100.39.1: أغمق شوي (كان 4.4:1)
    line = QFrame(); line.setFrameShape(QFrame.HLine); line.setStyleSheet("color:rgba(180,83,9,60);background:rgba(180,83,9,60);max-height:1px")
    h.addWidget(line, 1)
    return w


def _sec(page, v, title, cards):
    """عنوان قسم + شبكة بطاقاته، ويتسجّلوا على الصفحة حتى البحث يخفي العنوان لو ما ضل تحته شي."""
    t, g = _section_title(title), _grid(cards); v.addWidget(t); v.addWidget(g)
    if not hasattr(page, "_secs"):
        page._secs = []
    page._secs.append((t, g, cards))


def _grid(cards, cols=2):
    w = QWidget(); g = QGridLayout(w); g.setContentsMargins(0, 0, 0, 0); g.setSpacing(12)
    for i, c in enumerate(cards):
        g.addWidget(c, i // cols, i % cols)
    for k in range(cols):
        g.setColumnStretch(k, 1)
    return w


# ---------------------------------------------------------------- تفضيلات البرنامج كبطاقات
def make_prefs(win, repo, changed):
    """نفس حقول PrefsPanel (حتى نستعمل نفس الحفظ) لكن كبطاقات بمفاتيح."""
    from . import bgmode
    from .syscenter import PrefsPanel, START_PAGES, UI_SCALES, read_ui_scale
    p = PrefsPanel.__new__(PrefsPanel); QWidget.__init__(p); p.win, p.repo = win, repo
    v = QVBoxLayout(p); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
    p.scale = QComboBox()
    for val, t in UI_SCALES:
        p.scale.addItem(T(t), val)
    vals = [x for x, _ in UI_SCALES]; cur = read_ui_scale(); p.scale.setCurrentIndex(vals.index(cur) if cur in vals else 1)
    p.start = QComboBox()
    for k, t in START_PAGES:
        p.start.addItem(T(t), k)
    p.start.setCurrentIndex(max(0, p.start.findData(repo.setting("start_page", "home") or "home")))
    p.idle = QSpinBox(); p.idle.setRange(0, 240); p.idle.setSuffix(T(" دقيقة")); p.idle.setSpecialValueText(T("بدون قفل"))
    p.idle.setValue(int(repo.num_setting("idle_min", 15))); p.idle.setMinimumWidth(120)
    p.idle_sw = Switch(p.idle.value() > 0)
    p.anim = Switch(repo.setting("bg_anim", "1") != "0"); p.confirm = Switch(repo.setting("confirm_exit", "1") != "0")
    p.cur = QLineEdit(repo.setting("currency_symbol", "") or ""); p.cur.setPlaceholderText("₪"); p.cur.setMaximumWidth(90)
    p.h12 = Switch(repo.setting("clock_12h", "0") == "1"); p.bk = Switch(repo.setting("auto_backup", "1") == "1")
    p.hs = Switch(repo.setting("alert_on_start", "1") == "1")
    role = getattr(win, "net_role", "single") if win else "single"
    p.bgm = Switch(bgmode.wanted(repo, role))

    def idle_sw(on):
        if on and p.idle.value() == 0:
            p.idle.setValue(15)
        elif not on:
            p.idle.setValue(0)
        p.idle.setEnabled(on)
    p.idle_sw.toggled.connect(idle_sw); p.idle.setEnabled(p.idle_sw.isChecked())
    p.idle.valueChanged.connect(lambda val: p.idle_sw.setChecked(val > 0) if p.idle_sw.isChecked() != (val > 0) else None)
    p.cards = [
        ("الأمان والإغلاق", [SetCard("🔒", "قفل تلقائي", "يُقفل البرنامج عند عدم النشاط", p.idle_sw, p.idle),
                             SetCard("❓", "اسأل قبل الإغلاق", "رسالة تأكيد عند إغلاق البرنامج", p.confirm),
                             SetCard("💾", "نسخة احتياطية عند الإغلاق", "تُحفظ نسخة تلقائياً عند كل إغلاق", p.bk),
                             SetCard("🖥", "يعمل مع ويندوز وفي الخلفية", "مهم للسيرفر: يستمر عمل السحب والجوال وتيليجرام", p.bgm)]),
        ("الواجهة", [SetCard("✨", "حركات الواجهة", "أوقفها إذا كان الجهاز بطيئاً (وضع الأداء)", p.anim),
                     SetCard("🕐", "ساعة 12 ساعة", "ص / م بدل 24 ساعة", p.h12),
                     SetCard("🏠", "الصفحة الأولى", "تُفتح عند الدخول إلى البرنامج", None, p.start),
                     SetCard("🔤", "حجم الخط والواجهة", "يُطبَّق بعد إعادة التشغيل", None, p.scale)]),
        ("التشغيل", [SetCard("🩺", "فحص النظام عند الفتح", "يفحص الشبكة والقاعدة والأجهزة تلقائياً", p.hs),
                     SetCard("💱", "رمز العملة", "يظهر بجانب المبالغ في الكشوفات", None, p.cur)])]
    for title, cards in p.cards:
        _sec(p, v, title, cards)
    v.addStretch()
    for w in (p.anim, p.confirm, p.h12, p.bk, p.hs, p.bgm, p.idle_sw):
        w.toggled.connect(changed)
    p.idle.valueChanged.connect(changed); p.start.currentIndexChanged.connect(changed); p.scale.currentIndexChanged.connect(changed)
    p.cur.textChanged.connect(changed)
    p.snapshot = lambda: (p.scale.currentData(), p.start.currentData(), p.idle.value(), p.anim.isChecked(), p.confirm.isChecked(),
                          p.cur.text().strip(), p.h12.isChecked(), p.bk.isChecked(), p.hs.isChecked(), p.bgm.isChecked())
    p.saved = p.snapshot()

    def restore(s):
        for w, val in ((p.anim, s[3]), (p.confirm, s[4]), (p.h12, s[6]), (p.bk, s[7]), (p.hs, s[8]), (p.bgm, s[9])):
            w.setChecked(val)
        p.scale.setCurrentIndex(max(0, p.scale.findData(s[0]))); p.start.setCurrentIndex(max(0, p.start.findData(s[1])))
        p.idle_sw.setChecked(s[2] > 0); p.idle.setValue(s[2]); p.cur.setText(s[5])
    p.restore = restore

    def read():
        from .syscenter import read_ui_scale as rs
        return (rs(), repo.setting("start_page", "home") or "home", int(repo.num_setting("idle_min", 15)), repo.setting("bg_anim", "1") != "0",
                repo.setting("confirm_exit", "1") != "0", (repo.setting("currency_symbol", "") or "").strip(), repo.setting("clock_12h", "0") == "1",
                repo.setting("auto_backup", "1") == "1", repo.setting("alert_on_start", "1") == "1", bgmode.wanted(repo, role))
    p.read = read
    return p


def save_prefs(p):
    """نفس منطق PrefsPanel.save لكن بيكتب بس المفاتيح اللي تغيّرت؛ وضع الخلفية (ويندوز) بس لو مفتاحه تغيّر. يرجع True لو لازم إعادة تشغيل."""
    from . import bgmode
    from .syscenter import write_ui_scale
    new, old = p.snapshot(), p.saved
    st, win, repo = p.repo.set_setting, p.win, p.repo
    restart = False
    if new[0] != old[0]:
        write_ui_scale(new[0]); restart = True
    for i, key, val in ((1, "start_page", new[1]), (2, "idle_min", new[2]), (3, "bg_anim", "1" if new[3] else "0"),
                        (4, "confirm_exit", "1" if new[4] else "0"), (5, "currency_symbol", new[5]), (6, "clock_12h", "1" if new[6] else "0"),
                        (7, "auto_backup", "1" if new[7] else "0"), (8, "alert_on_start", "1" if new[8] else "0")):
        if new[i] != old[i]:
            st(key, val)
    if new[9] != old[9]:
        bgmode.set_wanted(repo, new[9], (win.user or {}).get("username") if win is not None and getattr(win, "user", None) else None)
        if win is not None:
            try:
                win.enable_background() if new[9] else win.disable_background()
            except Exception:
                import logging
                logging.getLogger(__name__).exception("background mode switch")
    if win is not None:
        win.idle_min = new[2]; win._remember_last = (new[1] == "last")
        ck = getattr(win, "clock", None)
        if ck is not None:
            ck.h12 = new[6]; ck.tick()
        bg = getattr(win, "bg", None)
        if bg is not None:
            bg.allow = new[3]; bg.set_theme("home" if getattr(win, "cur", "home") == "home" else "page")
    return restart


# ---------------------------------------------------------------- الإشعارات والتنبيهات كبطاقات
def make_alerts(repo, changed, start_sw):
    """نفس إعدادات AlertsPanel (التنبيهات التلقائية + إشعارات الشاشة) كبطاقات بمفاتيح؛ «افحص عند الفتح» مشترك مع التفضيلات."""
    from PySide6.QtCore import QTime
    from PySide6.QtWidgets import QTimeEdit
    from .. import health
    from . import notify
    w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10); g = notify.cfg
    w.repo = repo
    w.n_sound = Switch(g(repo, "notif_sound") == "1"); w.n_glow = Switch(g(repo, "notif_glow") == "1"); w.n_tmr = Switch(g(repo, "notif_tmr") == "1")
    w.n_quiet = Switch(g(repo, "notif_quiet") == "1")

    def tedit(val):
        te = QTimeEdit(QTime.fromString(val, "HH:mm")); te.setLayoutDirection(Qt.LeftToRight); te.setDisplayFormat("HH:mm"); te.setMinimumWidth(90)
        te.timeChanged.connect(changed); return te
    w.n_at = tedit(g(repo, "notif_tmr_at")); w.n_q1 = tedit(g(repo, "notif_quiet_from")); w.n_q2 = tedit(g(repo, "notif_quiet_to"))
    w.n_rep = QComboBox()
    for lab, m in (("لا تكرّر", 0), ("كل ربع ساعة", 15), ("كل نصف ساعة", 30), ("كل ساعة", 60), ("كل ساعتين", 120)):
        w.n_rep.addItem(T(lab), m)
    w.n_rep.setCurrentIndex(max(0, w.n_rep.findData(int(g(repo, "notif_repeat") or 0))))
    test = QPushButton(T("جرّب")); test.setCursor(Qt.PointingHandCursor); test.clicked.connect(lambda: notify.play_sound(repo))
    qbox = QWidget(); qh = QHBoxLayout(qbox); qh.setContentsMargins(0, 0, 0, 0)
    for x in (QLabel(T("من")), w.n_q1, QLabel(T("لـ")), w.n_q2):
        if isinstance(x, QLabel):
            x.setStyleSheet("background:transparent;font-weight:800")
        qh.addWidget(x)
    th = health.thresholds(lambda k, d="": repo.setting(k, d)); w.w = {}
    spins = []
    for k, emoji, title, sub, lo, hi, suf in (("alert_latency_ms", "🐢", "بطء الاتصال بالقاعدة", "نبّهني إذا الاتصال أبطأ من", 50, 5000, " ms"),
                                             ("alert_db_pct", "📦", "امتلاء قاعدة البيانات", "نبّهني إذا امتلأت أكثر من", 30, 99, " %"),
                                             ("alert_backup_days", "💾", "تأخّر النسخة الاحتياطية", "نبّهني إذا مرّ على آخر نسخة", 1, 60, " يوم"),
                                             ("alert_audit_rows", "📜", "حجم سجل التدقيق", "نبّهني إذا تجاوز", 10000, 50000000, " سجل")):
        sp = QSpinBox(); sp.setRange(lo, hi); sp.setValue(th[k]); sp.setSuffix(T(suf)); sp.setMinimumWidth(130)
        if k == "alert_audit_rows":
            sp.setSingleStep(50000)
        sp.valueChanged.connect(changed); w.w[k] = sp; spins.append(SetCard(emoji, title, sub, None, sp))
    w.dev = Switch(bool(th["alert_devices"])); w.tg = Switch((repo.setting("alert_telegram", "1") or "1") == "1"); w.start = start_sw
    _sec(w, v, "الإشعارات على الشاشة", [SetCard("🔊", "صوت الإشعار", "صوت مع كل إشعار جديد (إلا في ساعات الهدوء)", w.n_sound, test),
                       SetCard("🔔", "يضيء الجرس", "يبقى الجرس في الأعلى مضيئاً حتى تضغط «تمت المشاهدة»", w.n_glow),
                       SetCard("🌙", "من ليس لديه دوام غداً", "تذكير يومي بالإجازات والراحات", w.n_tmr, w.n_at),
                       SetCard("🔁", "تذكير متكرر حتى المشاهدة", "تكرار الإشعار حتى تتم مشاهدته", None, w.n_rep),
                       SetCard("🤫", "ساعات الهدوء", "يصل الإشعار دون صوت", w.n_quiet, qbox)])
    _sec(w, v, "التنبيهات التلقائية (فحص النظام كل نصف ساعة)", spins + [SetCard("✋", "توقف جهاز بصمة", "نبّهني إذا لم يستجب جهاز", w.dev),
                                                                     SetCard("✈️", "إرسال لتيليجرام المدير", "من «الأجهزة ‹ إعدادات الأجهزة»", w.tg)])
    v.addStretch()
    for x in (w.n_sound, w.n_glow, w.n_tmr, w.n_quiet, w.dev, w.tg):
        x.toggled.connect(changed)
    w.n_rep.currentIndexChanged.connect(changed)
    sw = (w.n_sound, w.n_glow, w.n_tmr, w.n_quiet, w.dev, w.tg)
    tm = (w.n_at, w.n_q1, w.n_q2)
    w.snapshot = lambda: (tuple(x.isChecked() for x in sw), tuple(x.time().toString("HH:mm") for x in tm), w.n_rep.currentData(),
                          tuple(sp.value() for sp in w.w.values()))

    def restore(s):
        for x, val in zip(sw, s[0]):
            x.setChecked(val)
        for x, val in zip(tm, s[1]):
            x.setTime(QTime.fromString(val, "HH:mm"))
        w.n_rep.setCurrentIndex(max(0, w.n_rep.findData(s[2])))
        for sp, val in zip(w.w.values(), s[3]):
            sp.setValue(val)
    w.restore = restore

    SW_KEYS = ("notif_sound", "notif_glow", "notif_tmr", "notif_quiet", "alert_devices", "alert_telegram")
    TM_KEYS = ("notif_tmr_at", "notif_quiet_from", "notif_quiet_to")

    def save(only=None):
        """بيكتب المفاتيح اللي اختلفت عن only (اللقطة المحفوظة)؛ بدون only بيكتب الكل."""
        st, new = repo.set_setting, w.snapshot()
        old = only or ((None,) * 6, (None,) * 3, object(), (None,) * len(w.w))
        for key, a, b in zip(SW_KEYS, new[0], old[0]):
            if a != b:
                st(key, "1" if a else "0")
        for key, a, b in zip(TM_KEYS, new[1], old[1]):
            if a != b:
                st(key, a)
        if new[2] != old[2]:
            st("notif_repeat", str(new[2] or 0))
        for key, a, b in zip(w.w.keys(), new[3], old[3]):
            if a != b:
                st(key, a)
    w.save = save

    def read():
        th2 = health.thresholds(lambda k, d="": repo.setting(k, d))
        return ((g(repo, "notif_sound") == "1", g(repo, "notif_glow") == "1", g(repo, "notif_tmr") == "1", g(repo, "notif_quiet") == "1",
                 bool(th2["alert_devices"]), (repo.setting("alert_telegram", "1") or "1") == "1"),
                (g(repo, "notif_tmr_at"), g(repo, "notif_quiet_from"), g(repo, "notif_quiet_to")),
                int(g(repo, "notif_repeat") or 0), tuple(th2[k] for k in w.w))
    w.read = read
    w.saved = w.snapshot()
    return w


# ---------------------------------------------------------------- عنصر القائمة الجانبية
class NavRow(QWidget):
    """سطر بالقائمة الكحلية: أيقونة بمربع، العنوان، وشارة «جديد» أو عدّاد المفعّل.
    100.41.0: أول قسم بكل مجموعة بيحمل رأسها (ذهبي فوق الكحلي — نفس الشكل بالوضعين)، والتحديد/التمرير بينرسم
    على جسم السطر بس (مش على الرأس)، فعدد عناصر القائمة = عدد الأقسام زي قبل."""
    def __init__(self, icon, title, sub, new=False, group=""):
        super().__init__(); self.setAttribute(Qt.WA_TransparentForMouseEvents); self.icon = icon; self._hover = False
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        self.head = None
        if group:
            self.head = QLabel(T(group)); self.head.setFixedHeight(HEAD_H); self.head.setObjectName("navgroup")
            self.head.setAlignment(Qt.AlignVCenter | Qt.AlignLeading)
            self.head.setStyleSheet("QLabel#navgroup{color:#F3D98B;font-weight:900;font-size:12.5px;padding:8px 12px 0 12px;background:transparent;"
                                    "letter-spacing:0.5px}")
            outer.addWidget(self.head)
        self.body = QFrame(); self.body.setObjectName("navbody"); self.body.setFixedHeight(NAV_H); outer.addWidget(self.body)
        h = QHBoxLayout(self.body); h.setContentsMargins(8, 4, 8, 4); h.setSpacing(10)
        self.ic = QLabel(); self.ic.setFixedSize(34, 34); self.ic.setAlignment(Qt.AlignCenter)
        self.t = QLabel(T(title)); self.s = QLabel(T(sub)); self.s.hide(); self.setToolTip(T(sub))
        self.new = QLabel(T("جديد"), self); self.new.setFixedHeight(18)
        self.new.setStyleSheet("border-radius:7px;padding:0 7px;font-weight:900;font-size:10.5px;background:#047857;color:#FFFFFF")   # 100.39.1: أبيض فوق أخضر فاتح كان 2.5:1
        self.cnt = QLabel("", self); self.cnt.setAlignment(Qt.AlignCenter); self.cnt.hide()
        h.addWidget(self.ic); h.addWidget(self.t, 1); h.addWidget(self.new); h.addWidget(self.cnt); self.new.setVisible(bool(new))
        for x in (self, self.ic, self.t, self.s, self.cnt, self.new, self.body) + ((self.head,) if self.head else ()):
            x.setProperty("royal_fixed", True)               # القائمة كحلية بالوضعين
        self.set_sel(False)

    def head_h(self):
        return HEAD_H if self.head is not None else 0

    def set_hover(self, on):
        if on != self._hover:
            self._hover = on; self._paint_body()

    def _paint_body(self):
        sel = getattr(self, "_sel", False)
        if sel:
            bg = ("background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 rgba(243,217,139,20),stop:1 rgba(243,217,139,62));"
                  "border-right:3px solid #F3D98B;")
        elif self._hover:
            bg = "background:rgba(255,255,255,14);"
        else:
            bg = "background:transparent;"
        self.body.setStyleSheet("QFrame#navbody{%sborder-radius:12px}" % bg)

    def set_sel(self, sel):
        from . import design2
        if getattr(self, "_sel_set", None) == bool(sel):      # 100.41.0 (الأداء): كل تنقّل كان يعيد رسم الـ19 سطر
            return
        self._sel_set = bool(sel)
        self._sel = sel; self._paint_body()
        self.ic.setPixmap(design2.pix(self.icon, 19, "#F3D98B", 1.9))
        self.ic.setStyleSheet("border-radius:10px;background:%s" % ("rgba(243,217,139,46)" if sel else "rgba(255,255,255,20)"))
        self._sel = sel; self._fit()
        self.cnt.setStyleSheet("border-radius:8px;padding:1px 7px;font-weight:900;font-size:10.5px;background:rgba(255,255,255,30);color:#E2E8F0")

    def _fit(self):
        """100.39.1: العنوان بيصغر شوي لحد ما يساع جنب الشارة — بالإنجليزي «Language and region» و«Notifications and sounds»
        كانوا ينقصّوا («Language and regio»)."""
        sel = getattr(self, "_sel", False); w = self.t.width()
        px = 14.5
        if w > 20:
            f = QFont(self.t.font()); f.setBold(True)
            while px > 11.5:
                f.setPixelSize(int(round(px))); f.setWeight(QFont.Black if sel else QFont.Bold)
                if QFontMetrics(f).horizontalAdvance(self.t.text()) <= w - 6:
                    break
                px -= 0.5
        self.t.setStyleSheet("font-size:%gpx;font-weight:%d;color:%s;background:transparent" % (px, 900 if sel else 700, "#F3D98B" if sel else "#FFFFFF"))
        self.t.setToolTip(self.t.text() if px < 14.5 else "")

    def resizeEvent(self, e):
        super().resizeEvent(e); self._fit()

    def showEvent(self, e):
        super().showEvent(e); QTimer.singleShot(0, self._fit)   # بعد ما الترجمة التلقائية تغيّر النص

    def set_count(self, on, total):
        self.cnt.setText("%d/%d" % (on, total) if total else ""); self.cnt.setVisible(bool(total)); self._fit()


class _Pages:
    """قائمة أقسام المركز: القسم يُبنى عند أول طلب له (pages[i]) — والمرور على الكل يبني الكل (للبحث)."""
    def __init__(self, body):
        self.body = body

    def __len__(self):
        return len(self.body.keys)

    def __getitem__(self, i):
        return self.body._ensure(range(len(self.body.keys))[i])

    def __iter__(self):
        return (self.body._ensure(i) for i in range(len(self.body.keys)))


class KpiTile(QFrame):
    """بطاقة حالة بالنظرة العامة: أيقونة ملوّنة، العنوان، القيمة، وكبسولة الحالة (سليم/تنبيه)."""
    def __init__(self, icon, cap):
        super().__init__(); self.setObjectName("kpitile"); self.icon = icon
        h = QHBoxLayout(self); h.setContentsMargins(14, 10, 14, 10); h.setSpacing(10)
        self.ic = QLabel(); self.ic.setFixedSize(42, 42); self.ic.setAlignment(Qt.AlignCenter); h.addWidget(self.ic)
        v = QVBoxLayout(); v.setSpacing(0); dk = _dark()
        c = QLabel(T(cap)); c.setStyleSheet("font-size:12px;font-weight:700;color:%s;background:transparent" % ("#94A3B8" if dk else "#5F6479"))
        self.val = QLabel("…"); self.val.setStyleSheet("font-size:14.5px;font-weight:900;background:transparent;color:%s" % ("#F1F5F9" if dk else "#141B3A"))
        # 100.39.1: النصوص بتنضغط بدل ما تفرض عرض — على شاشة 1366 كانت النظرة العامة تطلع 288px برّا الشاشة
        for lb in (c, self.val):
            lb.setMinimumWidth(0); lb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        v.addWidget(c); v.addWidget(self.val); h.addLayout(v, 1)
        self.pill = QLabel(""); self.pill.setAlignment(Qt.AlignCenter); h.addWidget(self.pill)
        self.setStyleSheet("QFrame#kpitile{background:%s;border:1px solid %s;border-radius:18px}" % (("#111827", "#334155") if dk else ("#FFFFFF", "#ECE8DE")))
        self.set("…")

    def set(self, text, color="", pill=""):
        """color: لون الحالة (أخضر افتراضياً). pill: نص الكبسولة (افتراضي حسب اللون)."""
        from . import design2
        col = color or "#10B981"
        self.val.setText(text); self.val.setToolTip(text)
        self.ic.setPixmap(design2.pix(self.icon, 22, col, 1.9)); self.ic.setStyleSheet("border-radius:13px;background:%s" % _tint(col, 30))
        label = pill or (T("سليم") if col in ("#10B981", "#15803D") else T("تنبيه") if col in ("#DC2626", "#B45309") else "")
        self.pill.setText("● " + label if label else ""); self.pill.setVisible(bool(label))
        # 100.39.1: نص الكبسولة بنفس اللون بس مقروء فوق خلفيتها الفاتحة/الغامقة
        self.pill.setStyleSheet("border-radius:8px;padding:1px 9px;font-weight:900;font-size:11.5px;color:%s;background:%s" % (col if _dark() else theme.fit(col, "#EEF2F0", 4.6), _tint(col, 30)))


def _muted():
    """100.39.1: رمادي النص الثانوي — #8A8FA3 كان 3.2:1 فوق الأبيض؛ هاد ≥ 5:1 بالوضعين."""
    return "#94A3B8" if _dark() else "#474C62"


def _tint(hex_color, alpha):
    from PySide6.QtGui import QColor
    c = QColor(hex_color)
    return "rgba(%d,%d,%d,%d)" % (c.red(), c.green(), c.blue(), alpha)


class LinkTile(QPushButton):
    def __init__(self, title, sub, ic):
        super().__init__(); self.setCursor(Qt.PointingHandCursor); self.setMinimumHeight(74); self.setObjectName("linktile")
        self.title_, self.sub_, self.kw_ = title, sub, ""
        h = QHBoxLayout(self); h.setContentsMargins(14, 10, 14, 10); h.setSpacing(12)
        il = QLabel(); il.setPixmap(theme.lux(ic, 38).pixmap(38, 38)); il.setAttribute(Qt.WA_TransparentForMouseEvents); h.addWidget(il)
        tv = QVBoxLayout(); tv.setSpacing(1)
        dk = _dark()
        t = QLabel(title); t.setStyleSheet("font-size:14.5px;font-weight:900;background:transparent;color:%s" % ("#F1F5F9" if dk else "#0F172A"))
        s = QLabel(sub); s.setStyleSheet("font-size:11.5px;font-weight:700;color:#64748B;background:transparent"); s.setWordWrap(True)
        for x in (t, s):
            x.setAttribute(Qt.WA_TransparentForMouseEvents); tv.addWidget(x)
        h.addLayout(tv, 1)
        ar = QLabel("‹" if self.layoutDirection() == Qt.RightToLeft else "›"); ar.setStyleSheet("font-size:22px;font-weight:900;color:#B8892E;background:transparent"); ar.setAttribute(Qt.WA_TransparentForMouseEvents)
        h.addWidget(ar)
        self.setStyleSheet("QPushButton#linktile{background:%s;border:1px solid %s;border-radius:18px;text-align:right}"
                           "QPushButton#linktile:hover{border:1.5px solid #C99A2E}QPushButton#linktile:disabled{background:transparent}" %
                           (("#111827", "#334155") if dk else ("#FFFFFF", "#ECE8DE")))

    def matches(self, q):
        return not q or q in self.title_.casefold() or q in self.sub_.casefold() or q in self.kw_.casefold()


def _card(name="setbox"):
    f = QFrame(); f.setObjectName(name); dk = _dark()
    f.setStyleSheet("QFrame#%s{background:%s;border:1px solid %s;border-radius:20px}QFrame#%s QLabel{background:transparent}" % (
        name, "#111827" if dk else "#FFFFFF", "#334155" if dk else "#ECE8DE", name))
    return f


def _ghost(text, icon=None, gold=False):
    """زر ثانوي (أو ذهبي) بالشكل المعتمد."""
    b = QPushButton(T(text)); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(38); dk = _dark(); b.setObjectName("goldbtn" if gold else "ghostbtn")
    if gold:
        b.setStyleSheet("QPushButton#goldbtn{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none;border-radius:12px;padding:0 20px;font-weight:900;font-size:14px}QPushButton#goldbtn:hover{background:#F3D98B}")
    else:
        b.setStyleSheet("QPushButton#ghostbtn{background:%s;color:%s;border:1.5px solid %s;border-radius:12px;padding:0 16px;font-weight:800;font-size:13.5px}"
                        "QPushButton#ghostbtn:hover{border-color:#C99A2E}" % (("#0B1220", "#E2E8F0", "#334155") if dk else ("#FFFFFF", "#141B3A", "#E6DCC3")))
    b.setProperty("royal_fixed", True)
    return b


class QuickRow(QWidget):
    """سطر بـ«الأكثر استخداماً»: أيقونة، عنوان، شرح، وأداة (مفتاح/قائمة) مربوطة بالإعداد الأصلي نفسه."""
    def __init__(self, icon, title, sub, ctl):
        super().__init__(); from . import design2
        h = QHBoxLayout(self); h.setContentsMargins(0, 7, 0, 7); h.setSpacing(12); dk = _dark()
        ic = QLabel(); ic.setFixedSize(38, 38); ic.setAlignment(Qt.AlignCenter); ic.setPixmap(design2.pix(icon, 20, "#B8892E", 1.9))
        ic.setStyleSheet("border-radius:12px;background:%s" % ("rgba(243,217,139,30)" if dk else "#F6F1E3")); h.addWidget(ic)
        tv = QVBoxLayout(); tv.setSpacing(0)
        t = QLabel(T(title)); t.setStyleSheet("font-size:15px;font-weight:800;background:transparent;color:%s" % ("#F1F5F9" if dk else "#141B3A")); tv.addWidget(t)
        if sub:
            sl = QLabel(T(sub)); sl.setStyleSheet("font-size:12px;font-weight:600;color:%s;background:transparent" % _muted()); tv.addWidget(sl)
        h.addLayout(tv, 1); h.addWidget(ctl)


def _mirror_switch(orig):
    """مفتاح ثانٍ لنفس الإعداد (يتحرّكان معاً) — فلا يوجد مصدران للقيمة."""
    m = Switch(orig.isChecked())
    m.toggled.connect(lambda on: orig.setChecked(on) if orig.isChecked() != on else None)
    orig.toggled.connect(lambda on: m.setChecked(on) if m.isChecked() != on else None)
    return m


def _mirror_combo(orig):
    m = QComboBox(); m.setMinimumWidth(140)
    for i in range(orig.count()):
        m.addItem(orig.itemText(i), orig.itemData(i))
    m.setCurrentIndex(orig.currentIndex())
    m.currentIndexChanged.connect(lambda i: orig.setCurrentIndex(i) if orig.currentIndex() != i else None)
    orig.currentIndexChanged.connect(lambda i: m.setCurrentIndex(i) if m.currentIndex() != i else None)
    return m


# ---------------------------------------------------------------- الجسم الكامل (للنافذة وللصفحة)
class SettingsBody(QWidget):
    """100.39.0 — مركز الإعدادات المعتمد: قائمة كحلية جانبية ببحث، رأس أبيض بأزرار التصدير/الاستيراد/الافتراضي،
    «نظرة عامة» (حالة النظام، الأكثر استخداماً، تخصيص الواجهة، توصيات)، ثم أقسام الإعدادات نفسها ببطاقات المفاتيح."""
    SECTIONS, GROUPS = SECTIONS, GROUPS
    TOOLS = True                                          # أزرار التصدير/الاستيراد/الافتراضي بالرأس (للإعدادات العامة)

    def __init__(self, win, repo, start="overview", go=None):
        super().__init__(); self.win, self.repo, self._go_cb = win, repo, go; dk = _dark()
        root = QHBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(16)
        # ---- القائمة الجانبية الكحلية
        side = self.side = QFrame(); side.setObjectName("setside"); side.setFixedWidth(300)
        side.setStyleSheet("QFrame#setside{background:qradialgradient(cx:1,cy:0,radius:1.4,fx:1,fy:0,stop:0 #24346F,stop:.55 #0E1838,stop:1 #070C20);border-radius:22px}")
        sv = QVBoxLayout(side); sv.setContentsMargins(12, 14, 12, 12); sv.setSpacing(8)
        self.q = QLineEdit(); self.q.setPlaceholderText(T("ابحث في كل الإعدادات…")); self.q.setClearButtonEnabled(True)
        self.q.setStyleSheet("QLineEdit{background:rgba(255,255,255,20);color:#FFFFFF;border:1px solid rgba(255,255,255,46);border-radius:12px;padding:8px 12px;font-size:13.5px;font-weight:700}"
                             "QLineEdit:focus{border-color:#F3D98B}")
        self.q.textChanged.connect(self._search); sv.addWidget(self.q)
        self.nav = QListWidget(); self.nav.setObjectName("setnav2"); self.nav.setSpacing(1)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.nav.setProperty("no_scrollfx", True)
        self.nav.setResizeMode(QListWidget.Adjust)            # عرض السطر يتبع عرض القائمة (وإلا خرجت شارة «جديد» عن الحافة)
        self.nav.setStyleSheet("QListWidget#setnav2{outline:0;border:none;background:transparent}"
                               "QListWidget#setnav2::item{border:none;margin:0;background:transparent}"
                               "QListWidget#setnav2::item:hover{background:transparent}"
                               "QListWidget#setnav2::item:selected{background:transparent;border:none}")
        self.nav.setMouseTracking(True); self.nav.itemEntered.connect(self._nav_hover); self.nav.viewport().installEventFilter(self)
        sv.addWidget(self.nav, 1); root.addWidget(side)
        right = QVBoxLayout(); right.setSpacing(14); root.addLayout(right, 1)
        # ---- الرأس الأبيض
        hdr = self.hdr = _card("sethdr"); hh = QHBoxLayout(hdr); hh.setContentsMargins(22, 14, 22, 14); hh.setSpacing(12)
        from . import design2
        ic = self.h_ic = QLabel(); ic.setFixedSize(52, 52); ic.setAlignment(Qt.AlignCenter); ic.setPixmap(design2.pix("settings", 28, "#0E1838", 1.9))
        ic.setStyleSheet("border-radius:16px;background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E)"); hh.addWidget(ic)
        tv = QVBoxLayout(); tv.setSpacing(0)
        self.h_title = QLabel(T("الإعدادات")); self.h_title.setStyleSheet("font-size:24px;font-weight:900;color:%s" % ("#F1F5F9" if dk else "#141B3A"))
        self.h_sub = QLabel(T("حالة البرنامج وأهم الإعدادات العامة")); self.h_sub.setStyleSheet("font-size:13px;font-weight:600;color:%s" % _muted())
        self.h_sub.setWordWrap(True)                          # 100.39.1: الشرح الطويل كان يفرض عرض أكبر من شاشة 1366 (مسطرة أفقية وأزرار نصّها برّا)
        tv.addWidget(self.h_title); tv.addWidget(self.h_sub); hh.addLayout(tv, 1)
        self.b_export, self.b_import, self.b_reset = _ghost("تصدير الإعدادات"), _ghost("استيراد"), _ghost("استعادة الافتراضي")
        self.b_export.clicked.connect(self.export_settings); self.b_import.clicked.connect(self.import_settings); self.b_reset.clicked.connect(self.reset_layout)
        from .. import uiprefs
        admin = uiprefs.is_admin(getattr(win, "user", None))
        for b in (self.b_export, self.b_import, self.b_reset):
            hh.addWidget(b); b.setVisible(self.TOOLS)
        for b in (self.b_export, self.b_import):              # التصدير والاستيراد للمدير فقط (فيهما تخطيطات وصلاحيات كل المستخدمين)
            b.setEnabled(admin); b.setToolTip("" if admin else T("للمدير فقط"))
        right.addWidget(hdr)
        self.stack = QStackedWidget(); right.addWidget(self.stack, 1)
        # ---- شريط التغييرات غير المحفوظة
        self.bar = QFrame(); self.bar.setObjectName("dirtybar")
        self.bar.setStyleSheet("QFrame#dirtybar{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0B1430,stop:1 #1E2B5E);border-radius:16px}"
                               "QLabel{background:transparent;color:#FFFFFF;font-weight:900;font-size:14px}")
        bh = QHBoxLayout(self.bar); bh.setContentsMargins(18, 10, 18, 10)
        self.bar_lbl = QLabel(); bh.addWidget(self.bar_lbl, 1)
        self.b_undo = QPushButton("↶  " + T("تراجع")); self.b_save = QPushButton(T("حفظ التغييرات"))
        self.b_undo.setStyleSheet("QPushButton{background:transparent;color:#FFFFFF;border:1px solid rgba(255,255,255,80);border-radius:12px;padding:8px 18px;font-weight:900}")
        self.b_save.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none;border-radius:12px;padding:8px 20px;font-weight:900}")
        for b in (self.b_undo, self.b_save):
            b.setCursor(Qt.PointingHandCursor); bh.addWidget(b)
        self.b_undo.clicked.connect(self._undo); self.b_save.clicked.connect(self._save)
        self.bar.hide(); right.addWidget(self.bar)
        for x in [side, self.bar, self.nav, self.q, hdr] + hdr.findChildren(QWidget) + self.bar.findChildren(QWidget):
            x.setProperty("royal_fixed", True)               # ألوانها محسوبة هنا للوضعين
        # ---- الأقسام: «الأمان والقفل» و«الإشعارات» تُبنيان فوراً (نظرة عامة تربط مفاتيحهما وشريط الحفظ يتابعهما)،
        # وباقي الأقسام تُبنى عند أول فتح أو أول بحث — ففتح الإعدادات صار أسرع بثلاث مرات.
        self.keys, self.rows, self.prefs, self.alerts, self._last = [k[0] for k in self.SECTIONS], [], None, None, None
        self.fin = self.rep = None
        self._built, self._areas = {}, []
        self.pages = _Pages(self)
        heads = {first: g for g, first in self.GROUPS}
        for key, icon, title, sub, new in self.SECTIONS:
            row = NavRow(icon, title, sub, new, heads.get(key, ""))
            it = QListWidgetItem(); it.setSizeHint(QSize(250, NAV_H + row.head_h())); self.nav.addItem(it)
            self.nav.setItemWidget(it, row); self.rows.append(row)
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame)
            sc.setStyleSheet("QScrollArea{background:transparent}QScrollArea>QWidget>QWidget{background:transparent}")
            self.stack.addWidget(sc); self._areas.append(sc)
        for k in ("prefs", "alerts"):
            if k in self.keys:
                self._ensure(self.keys.index(k))
        self.nav.currentRowChanged.connect(self._sel)
        self.nav.setCurrentRow(self.keys.index(start) if start in self.keys else 0)
        # 100.39.1: أول حرف بالبحث كان يبني كل الأقسام دفعة وحدة (~400ms تعليق). هلق بتنبنى قسم قسم وقت الفراغ بعد الفتح.
        self._idle = QTimer(self); self._idle.setInterval(60); self._idle.timeout.connect(self._idle_build)
        QTimer.singleShot(1500, self._idle.start)

    def _nav_hover(self, item):
        r = self.nav.row(item)
        for i, row in enumerate(self.rows):
            row.set_hover(i == r)

    def eventFilter(self, o, e):
        """رأس المجموعة مش زر: الضغط عليه ما بيختار القسم اللي تحته، وطلوع الماوس بيشيل التمرير."""
        from PySide6.QtCore import QEvent
        try:
            vp = self.nav.viewport()
        except RuntimeError:
            return False
        if o is vp:
            if e.type() == QEvent.Leave:
                for row in self.rows:
                    row.set_hover(False)
            elif e.type() in (QEvent.MouseButtonPress, QEvent.MouseButtonDblClick, QEvent.MouseButtonRelease):
                it = self.nav.itemAt(e.position().toPoint())
                if it is not None:
                    row = self.rows[self.nav.row(it)]
                    if row.head_h() and e.position().y() - self.nav.visualItemRect(it).top() < row.head_h():
                        return True
        return super().eventFilter(o, e)

    def _idle_build(self):
        try:
            if not self.isVisible():
                return
            i = next((n for n in range(len(self.keys)) if n not in self._built), None)
            if i is None:
                self._idle.stop(); return
            self._ensure(i)
        except RuntimeError:                               # الصفحة انسكّرت
            pass

    def _ensure(self, i):
        """يبني قسماً عند أول حاجة له ويرجعه."""
        w = self._built.get(i)
        if w is None:
            w = self._built[i] = self._build(self.keys[i]); self._areas[i].setWidget(w)
            for cb in w.findChildren(QCheckBox):
                cb.toggled.connect(self._counts)
            self._count_row(i)
            if self.keys[i] == "overview":
                QTimer.singleShot(0, self._kpis)
        return w

    # ---------------------------------------------------------- بناء كل قسم
    def _build(self, k):
        from .syscenter import AppearancePanel
        if k == "prefs":
            self.prefs = make_prefs(self.win, self.repo, self._dirty)
            return self.prefs
        if k == "appearance":
            return AppearancePanel(self.win, self.repo)
        if k == "alerts":
            self.alerts = make_alerts(self.repo, self._dirty, self.prefs.hs)
            return self.alerts
        if k == "overview":
            return self._overview()
        if k == "customize":
            return self._customize()
        if k == "home":                                   # 100.41.0: «المداومون الآن» — طريقة العرض وخياراتها
            from .dutyset import DutySettings
            return DutySettings(self.win, self.repo)
        if k == "region":
            return self._region()
        if k == "finance":
            from . import setfin
            self.fin = setfin.make_finance(self.win, self.repo, self._dirty)
            return self._with_links(self.fin, k)
        if k in ("company", "print"):                      # 100.53.0: الصفحة نفسها جوّا الإعدادات (كانت بطاقة بتطلّعك برّا)
            return self._embed({"company": "company", "print": "reportdesign"}[k])
        if k == "reports":
            from . import setfin
            self.rep = setfin.make_reports(self.win, self.repo, self._dirty); self.rep.go = self._go
            return self.rep
        return self._links(k)

    def _embed(self, key):
        """صفحة البرنامج نفسها (بصلاحياتها) كقسم داخل الإعدادات، بلا رأسها الملوّن (الرأس الأبيض فوق بيحمل العنوان)."""
        w = self.win.embed_page(key) if self.win is not None and hasattr(self.win, "embed_page") else None
        if w is None:
            return QWidget()
        w.setProperty("embedded", True)
        return w

    def _with_links(self, page, k):
        """صفحة + اختصارات الأقسام المرتبطة تحتها (نفس بطاقات LinkTile)."""
        lk = self._links(k)
        page.layout().insertWidget(page.layout().count() - 1, lk)
        page._secs = getattr(page, "_secs", []) + getattr(lk, "_secs", [])
        return page

    def _overview(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(14); dk = _dark()
        kp = QGridLayout(); kp.setSpacing(12)
        self.k_db, self.k_bk, self.k_dev, self.k_lic, self.k_ver = (KpiTile("db", "قاعدة البيانات"), KpiTile("sync", "آخر نسخة احتياطية"),
                                                                    KpiTile("finger", "أجهزة البصمة"), KpiTile("shield", "الترخيص"), KpiTile("flag", "الإصدار"))
        for n, k in enumerate((self.k_db, self.k_bk, self.k_dev, self.k_lic, self.k_ver)):   # 100.39.1: صفين (3 + 2) بدل صف واحد
            kp.addWidget(k, n // 3, n % 3)
        for c in range(3):
            kp.setColumnStretch(c, 1)
        v.addLayout(kp)
        two = QHBoxLayout(); two.setSpacing(14); v.addLayout(two, 1)
        # الأكثر استخداماً — أدوات مربوطة بنفس إعدادات «الأمان والقفل» و«الإشعارات»
        most = _card("mostbox"); mv = QVBoxLayout(most); mv.setContentsMargins(22, 14, 22, 12); mv.setSpacing(0)
        ht = QLabel("☆  " + T("الأكثر استخداماً") + "  <span style='font-size:12px;color:#5F6479;font-weight:600'>· " + T("التغيير يُحفظ من شريط الحفظ تحت") + "</span>")
        ht.setStyleSheet("font-size:18px;font-weight:900;color:%s" % ("#F1F5F9" if dk else "#141B3A")); mv.addWidget(ht)
        p, a = self.prefs, self.alerts
        lang = QPushButton("English" if _lang() == "ar" else "العربية"); lang.setCursor(Qt.PointingHandCursor); lang.setObjectName("ghostbtn")
        lang.setStyleSheet("QPushButton{border:1.5px solid #E6DCC3;border-radius:10px;padding:5px 16px;font-weight:800;background:transparent}QPushButton:hover{border-color:#C99A2E}")
        lang.clicked.connect(self._switch_lang)
        rows = [QuickRow("lock", "قفل تلقائي", "يُقفل البرنامج عند عدم النشاط", _mirror_switch(p.idle_sw)),
                QuickRow("sync", "نسخة احتياطية عند الإغلاق", "تلقائي", _mirror_switch(p.bk)),
                QuickRow("home", "الصفحة الأولى", "", _mirror_combo(p.start)),
                QuickRow("bars", "حجم الخط والواجهة", "", _mirror_combo(p.scale)),
                QuickRow("globe", "لغة البرنامج", "العربية / English", lang),
                QuickRow("timer", "ساعة 12 ساعة", "ص / م بدل 24 ساعة", _mirror_switch(p.h12)),
                QuickRow("bell", "صوت التنبيهات", "", _mirror_switch(a.n_sound)),
                QuickRow("speed", "زر أداء الجهاز", "زر صغير بالأعلى يعرض الذاكرة والمعالج وسرعة البرنامج والشبكة عند الضغط", self._sysbar_switch())]
        for n, r in enumerate(rows):
            mv.addWidget(r)
            if n < len(rows) - 1:
                ln = QFrame(); ln.setFixedHeight(1); ln.setStyleSheet("background:%s" % ("#1F2937" if dk else "#F3EFE5")); mv.addWidget(ln)
        mv.addStretch(); two.addWidget(most, 13)
        col = QVBoxLayout(); col.setSpacing(14); two.addLayout(col, 10)
        cz = QFrame(); cz.setObjectName("czbox"); cz.setProperty("royal_fixed", True)
        cz.setStyleSheet("QFrame#czbox{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0E1838,stop:1 #24346F);border-radius:20px}QFrame#czbox QLabel{background:transparent}")
        ch = QHBoxLayout(cz); ch.setContentsMargins(20, 16, 20, 16); ch.setSpacing(14)
        from . import design2
        ci = QLabel(); ci.setFixedSize(52, 52); ci.setAlignment(Qt.AlignCenter); ci.setPixmap(design2.pix("grid", 28, "#F3D98B", 1.9)); ci.setStyleSheet("border-radius:16px;background:rgba(243,217,139,38)")
        ct = QLabel("<b style='font-size:18px;color:#F3D98B'>%s</b><br><span style='font-size:13px;color:#CBD5E1'>%s</span>" % (
            T("تخصيص الواجهة"), T("رتّب الشاشة الرئيسية وأضف بطاقات وغيّر المقاسات، والبرنامج ظاهر تحتك"))); ct.setWordWrap(True)
        cb = _ghost("فتح", gold=True); cb.clicked.connect(self._open_customizer)
        for x in (ci, ct):
            x.setProperty("royal_fixed", True)
        ch.addWidget(ci); ch.addWidget(ct, 1); ch.addWidget(cb); col.addWidget(cz)
        rec = _card("recbox"); self.rec_v = QVBoxLayout(rec); self.rec_v.setContentsMargins(20, 14, 20, 14); self.rec_v.setSpacing(8)
        rt = QLabel(T("توصيات النظام")); rt.setStyleSheet("font-size:18px;font-weight:900;color:%s" % ("#F1F5F9" if dk else "#141B3A")); self.rec_v.addWidget(rt)
        self.rec_host = QVBoxLayout(); self.rec_host.setSpacing(8); self.rec_v.addLayout(self.rec_host); self.rec_v.addStretch()
        col.addWidget(rec, 1)
        self.last_bar = QFrame(); self.last_bar.setObjectName("lastbar"); self.last_bar.setProperty("royal_fixed", True)
        self.last_bar.setStyleSheet("QFrame#lastbar{background:%s;border:1.5px solid #E9C46A;border-radius:16px}QFrame#lastbar QLabel{background:transparent;font-weight:700;font-size:13.5px;color:%s}" % (
            ("#2A230F", "#F8E7B5") if dk else ("#FFF7E0", "#141B3A")))
        lh = QHBoxLayout(self.last_bar); lh.setContentsMargins(16, 8, 12, 8)
        self.last_lbl = QLabel(""); lh.addWidget(self.last_lbl, 1); lb = _ghost("تراجع"); lb.setMinimumHeight(30); lb.clicked.connect(self._undo_last); lh.addWidget(lb)
        self.last_bar.hide(); col.addWidget(self.last_bar)
        return w

    def _sysbar_switch(self):
        """100.52.0: يُحفظ فوراً لهذا المستخدم ويتطبّق على الرئيسية مباشرة."""
        from .. import uiprefs
        user = getattr(self.win, "user", None)
        sw = Switch(uiprefs.sysbar_on(self.repo, user)); sw.setObjectName("sysbar_sw")

        def flip(on):
            uiprefs.set_sysbar(self.repo, user, on)
            bar = getattr(self.win, "perf_btn", None)
            if bar is not None:
                bar.setVisible(on)
                try:
                    self.win._fit_home()
                except Exception:
                    pass
        sw.toggled.connect(flip)
        return sw

    def _rec_row(self, mark, title, sub, color, btn="", fn=None):
        dk = _dark(); f = QFrame(); f.setObjectName("recrow"); f.setProperty("royal_fixed", True)
        f.setStyleSheet("QFrame#recrow{background:%s;border-radius:12px;border-right:4px solid %s}QFrame#recrow QLabel{background:transparent}" % ("#0B1220" if dk else "#FBFAF6", color))
        h = QHBoxLayout(f); h.setContentsMargins(12, 8, 12, 8); h.setSpacing(10)
        m = QLabel(mark); m.setStyleSheet("font-size:18px;color:%s" % color); h.addWidget(m)
        t = QLabel("<b style='font-size:14.5px;color:%s'>%s</b><br><span style='font-size:12px;color:%s'>%s</span>" % ("#F1F5F9" if dk else "#141B3A", title, "#94A3B8" if dk else "#5F6479", sub)); t.setWordWrap(True); h.addWidget(t, 1)
        if btn and fn:
            b = _ghost(btn); b.setMinimumHeight(30); b.clicked.connect(fn); h.addWidget(b)
        return f

    def _customize(self):
        from .. import uiprefs
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(12); dk = _dark()
        user = getattr(self.win, "user", None)
        ok = uiprefs.can_any(self.repo, user) if user is not None else True
        box = _card("czpage"); bv = QVBoxLayout(box); bv.setContentsMargins(24, 20, 24, 20); bv.setSpacing(10)
        t = QLabel(T("تخصيص الواجهة")); t.setStyleSheet("font-size:20px;font-weight:900;color:%s" % ("#F1F5F9" if dk else "#141B3A")); bv.addWidget(t)
        d = QLabel(T("تُفتح لوحة صغيرة عائمة فوق البرنامج: اضغط على أي بطاقة في الشاشة الرئيسية لتحديدها، ثم غيّر مقاسها ومكانها وإظهارها، أو أضف بطاقات جديدة من المكتبة أو صمّم بطاقتك من «صانع البطاقات». يظهر كل تغيير فوراً على الشاشة. الشريط الرئيسي والقوائم ثابتة."))
        d.setWordWrap(True); d.setStyleSheet("font-size:13.5px;font-weight:600;color:%s" % _muted()); bv.addWidget(d)
        hb = QHBoxLayout(); go = _ghost("فتح تخصيص الواجهة", gold=True); go.clicked.connect(self._open_customizer); go.setEnabled(ok); hb.addWidget(go)
        if user is not None and uiprefs.is_admin(user):
            pb = _ghost("صلاحيات المستخدمين للتخصيص"); pb.clicked.connect(self._open_ui_perms); hb.addWidget(pb)
        hb.addStretch(); bv.addLayout(hb)
        if not ok:
            no = QLabel(T("لم يسمح لك المدير بتخصيص الواجهة، يمكنك طلب ذلك منه.")); no.setStyleSheet("color:#B45309;font-weight:800"); bv.addWidget(no)
        v.addWidget(box); v.addStretch()
        return w

    def _region(self):
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10); p = self.prefs
        lang = _ghost("English" if _lang() == "ar" else "العربية"); lang.clicked.connect(self._switch_lang)
        _sec(w, v, "اللغة والمنطقة", [SetCard("🌐", "لغة البرنامج", "العربية أو English: يُعاد فتح البرنامج لتطبيقها", None, lang),
                                      SetCard("🕐", "ساعة 12 ساعة", "ص / م بدل 24 ساعة", _mirror_switch(p.h12)),
                                      SetCard("🏠", "الصفحة الأولى", "تُفتح عند الدخول إلى البرنامج", None, _mirror_combo(p.start))])
        v.addStretch()
        return w

    def _switch_lang(self):
        if self.confirm_leave() and self.win is not None and hasattr(self.win, "_toggle_lang"):
            self.win._toggle_lang()

    def _open_customizer(self):
        if not self.confirm_leave():
            return
        if self._go_cb:
            self._go_cb("__customize__")

    def _open_ui_perms(self):
        if not self.confirm_leave():
            return
        if self._go_cb:
            self._go_cb("__uiperms__")

    def _links(self, k):
        from .app import SECTIONS as APP
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        title = next(x[2] for x in self.SECTIONS if x[0] == k)
        tiles = []
        for key in LINKS.get(k, ()):
            if key not in APP:
                continue
            t, ic, _c1, _c2, _perm, s = APP[key]
            b = LinkTile(T(t), T(s), ic)
            if key in LINK_KW:
                b.kw_ = T(LINK_KW[key])
            if self.win is not None and hasattr(self.win, "can_sec") and not self.win.can_sec(key):
                b.setEnabled(False); b.setToolTip(T("ليس لديك صلاحية لهذا القسم"))
            b.clicked.connect(lambda _=False, kk=key: self._go(kk)); tiles.append(b)
        _sec(w, v, title, tiles)
        if k == "about":
            from .app import VERSION
            try:
                from zkapp import license as lic
                mid = lic.machine_id()
            except Exception:
                mid = "—"
            info = [("🏷", "الإصدار", __import__("zkdesk.verinfo", fromlist=["with_build"]).with_build(VERSION)), ("🖥", "رقم هذا الجهاز", mid),
                    ("🗄", "قاعدة البيانات", "SQL Server" if self.repo.db.kind == "mssql" else T("SQLite (مدمجة)")),
                    ("cpu", "تطوير", "Osama Zidan IT & Communication Technology")]
            cards = []
            for e, t, val in info:
                lb = QLabel(str(val)); lb.setTextInteractionFlags(Qt.TextSelectableByMouse); lb.setStyleSheet("font-weight:900;background:transparent")
                cards.append(SetCard(e, t, "", None, lb))
            v.insertWidget(0, _grid(cards))
        v.addStretch()
        return w

    def _go(self, key):
        if not self.confirm_leave():
            return
        if self._go_cb:
            self._go_cb(key)

    def confirm_leave(self):
        """قبل ما نطلع وفي تغييرات مش محفوظة: نسأل؛ «لا» = نضل هون."""
        if not self.pending():
            return True
        from .pages import ask
        if ask(self, T("لديك تغييرات غير محفوظة في التفضيلات. الإغلاق دون حفظ؟")):
            self._undo(); return True
        return False

    # ---------------------------------------------------------- تفاعل
    def _sel(self, i):
        if i < 0:
            return
        w = self._ensure(i); self.stack.setCurrentIndex(i)
        if w.property("embedded") and hasattr(w, "refresh") and getattr(w, "_shown_once", False):
            try:
                w.refresh()                                 # صفحة مدمجة: بياناتها تتحدّث كل ما ترجعلها
            except Exception:
                import logging
                logging.getLogger(__name__).exception("embedded refresh failed")
        w._shown_once = True
        for k, r in enumerate(self.rows):
            r.set_sel(k == i)
        key = self.keys[i]                                  # 100.41.0: الرأس بيحمل اسم القسم المفتوح وشرحه
        from . import design2
        self.h_ic.setPixmap(design2.pix("settings" if key == "overview" else next(x[1] for x in self.SECTIONS if x[0] == key), 28, "#0E1838", 1.9))
        if key == "overview":
            self.h_title.setText(T("الإعدادات")); self.h_sub.setText(T("حالة البرنامج وأهم الإعدادات العامة"))
        else:
            sec = next(x for x in self.SECTIONS if x[0] == key)
            self.h_title.setText(T(sec[2])); self.h_sub.setText(T(HDR_SUB.get(key, sec[3])))

    def _count_row(self, i):
        if self.keys[i] == "reports":                      # مفاتيح الأعمدة مش إعدادات «مفعّلة» — بلا عدّاد
            self.rows[i].set_count(0, 0); return
        cbs = self._built[i].findChildren(QCheckBox)
        self.rows[i].set_count(sum(1 for c in cbs if c.isChecked()), len(cbs))

    def _counts(self, *_):
        for i in self._built:
            self._count_row(i)

    def _eds(self):
        extra = [e for e, _n in getattr(self, "extra_eds", ())]
        return [e for e in [self.prefs, self.alerts, self.fin, self.rep] + extra if e is not None and hasattr(e, "saved")]

    def _n_changed(self, e):
        return sum(1 for x, y in zip(_flat(e.snapshot()), _flat(e.saved)) if x != y)

    def _dirty(self, *_):
        n = sum(self._n_changed(e) for e in self._eds())
        self.bar_lbl.setText((T("لديك %d تغييرات غير محفوظة") % n)); self.bar.setVisible(n > 0)

    def _undo(self):
        for e in self._eds():
            e.restore(e.saved)
        self._dirty()

    def _save(self):
        """بنحفظ بس اللي تغيّر (ما بنرجّع قيم قديمة فوق تغييرات انعملت من مكان ثاني)."""
        from .pages import say
        msgs = []
        before = [(e, e.saved) for e in self._eds() if self._n_changed(e)]
        if before:
            self._last = before
        if self.alerts is not None and self._n_changed(self.alerts):
            self.alerts.save(only=self.alerts.saved); self.alerts.saved = self.alerts.snapshot(); msgs.append(T("الإشعارات والتنبيهات"))
            w = self.win
            if w is not None and hasattr(w, "notify"):
                try:
                    w._bell_update(w.notify.count())
                except Exception:
                    pass
        restart = False
        if self.prefs is not None and self._n_changed(self.prefs):
            restart = save_prefs(self.prefs); self.prefs.saved = self.prefs.snapshot(); msgs.append(T("التفضيلات"))
        for ed, name in [(self.fin, "إعدادات الرواتب"), (self.rep, "التقارير")] + list(getattr(self, "extra_eds", ())):      # 100.41.0
            if ed is not None and self._n_changed(ed):
                try:
                    ed.save()
                except Exception as ex:
                    say(self, T("تعذّر حفظ %s: %s") % (T(name), ex), True, "الإعدادات"); continue
                ed.saved = ed.snapshot(); msgs.append(T(name))
        self._dirty()
        if msgs and getattr(self, "last_bar", None) is not None and self._last:
            import time as _t
            self.last_lbl.setText("↩  " + T("آخر حفظ") + ": " + "، ".join(msgs) + " — " + _t.strftime("%H:%M")); self.last_bar.show()
        if msgs:
            say(self, T("تم الحفظ: ") + "، ".join(msgs) + (T(" أعد تشغيل البرنامج ليتغيّر حجم الواجهة.") if restart else ""), False, "الإعدادات")

    def reload(self):
        """يرجع يقرأ القيم من القاعدة (لو انغيّرت من نافذة ⚙ أو جهاز ثاني) — بس إذا ما في تغييرات مش محفوظة."""
        if self.pending():
            return
        for e in self._eds():
            fresh = e.read()
            e.restore(fresh); e.saved = e.snapshot()
        self._dirty(); self._kpis()

    def pending(self):
        return any(self._n_changed(e) for e in self._eds())

    def _search(self, text):
        q = (text or "").strip().casefold()
        first = None
        for i in (range(len(self.keys)) if q else sorted(self._built)):      # البحث يبني كل الأقسام عند أول حرف فقط
            w = self._ensure(i); hit = False
            for c in w.findChildren(QWidget):
                if isinstance(c, _SEARCHABLE()):
                    ok = c.matches(q); c.setVisible(ok); hit = hit or ok
            for t, g, cards in getattr(w, "_secs", ()):
                vis = (not q) or any(c.matches(q) for c in cards)
                t.setVisible(vis); g.setVisible(vis)
            if q and hit and first is None:
                first = i
            nav_hit = bool(q) and self._nav_matches(i, q)
            self.nav.item(i).setHidden(bool(q) and not hit and not nav_hit)
            if q and first is None and nav_hit:
                first = i
        if first is not None and self.nav.item(self.nav.currentRow()).isHidden():
            self.nav.setCurrentRow(first)
        elif first is not None and q:
            cur = self.nav.currentRow()
            if not any(not c.isHidden() for c in self.pages[cur].findChildren(QWidget) if isinstance(c, _SEARCHABLE())):
                self.nav.setCurrentRow(first)

    def _nav_matches(self, i, q):
        """عنوان القسم وشرحه وكلمات بحثه الإضافية (بلغة الواجهة)."""
        key = self.keys[i]; sec = next(x for x in self.SECTIONS if x[0] == key)
        texts = (self.rows[i].t.text(), T(sec[3]), T(SEARCH_KW[key]) if key in SEARCH_KW else "")
        return any(q in t.casefold() for t in texts if t)

    def _undo_last(self):
        """يرجّع آخر حفظ (القيم التي كانت قبله) ويحفظها."""
        if not self._last or self.pending():
            return
        for e, old in self._last:
            e.restore(old)
        self._last = None; self.last_bar.hide(); self._save(); self.last_bar.hide()

    # ---------------------------------------------------------- تصدير / استيراد / افتراضي
    def _export_data(self):
        rows = self.repo.db.q("SELECT k, v FROM meta WHERE k LIKE 'cfg_%'")
        return {r["k"][4:]: r["v"] for r in rows if r["k"][4:].startswith(EXPORT_PREFIXES)}

    def export_settings(self):
        from .. import uiprefs
        if not uiprefs.is_admin(getattr(self.win, "user", None)):
            return
        import json
        from PySide6.QtWidgets import QFileDialog
        from .pages import say
        path, _ = QFileDialog.getSaveFileName(self, T("تصدير الإعدادات"), "aurex-settings.json", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump({"app": "AUREX HR PRO", "kind": "settings", "data": self._export_data()}, f, ensure_ascii=False, indent=1)
        except OSError as e:
            return say(self, T("تعذّر حفظ الملف: %s") % e, True, "الإعدادات")
        say(self, T("تم تصدير الإعدادات (التفضيلات والتنبيهات وتخطيطات الواجهة، بدون كلمات سر أو تراخيص)."), False, "الإعدادات")

    def apply_import(self, data):
        """يطبّق إعدادات مستوردة (المفاتيح المسموحة فقط). يرجع عدد ما طُبّق."""
        n = 0
        for k, val in (data or {}).items():
            if isinstance(k, str) and k.startswith(EXPORT_PREFIXES) and isinstance(val, (str, int, float)):
                self.repo.set_setting(k, str(val)); n += 1
        return n

    def import_settings(self):
        from .. import uiprefs
        if not uiprefs.is_admin(getattr(self.win, "user", None)):
            return
        import json
        from PySide6.QtWidgets import QFileDialog
        from .pages import ask, say
        if self.pending():
            return say(self, T("احفظ تغييراتك أو تراجع عنها أولاً."), True, "الإعدادات")
        path, _ = QFileDialog.getOpenFileName(self, T("استيراد الإعدادات"), "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, encoding="utf-8") as f:
                doc = json.load(f)
            data = doc["data"] if isinstance(doc, dict) and doc.get("kind") == "settings" else None
        except (OSError, ValueError, KeyError, TypeError):
            data = None
        if not isinstance(data, dict):
            return say(self, T("الملف ليس ملف إعدادات AUREX HR PRO صالحاً."), True, "الإعدادات")
        if not ask(self, T("استيراد %d إعداد من الملف؟ القيم الحالية لهذه الإعدادات ستُستبدل.") % len(data)):
            return
        n = self.apply_import(data); self.reload()
        say(self, T("تم استيراد %d إعداد.") % n, False, "الإعدادات")

    def reset_layout(self):
        """«استعادة الافتراضي»: يرجّع تخطيط واجهتك (ترتيب ومقاسات وبطاقات الرئيسية) للافتراضي — لا يمس بيانات ولا إعدادات النظام."""
        from .. import uiprefs
        from .pages import ask, say
        if not ask(self, T("إعادة تخطيط واجهتك (ترتيب ومقاسات وبطاقات الشاشة الرئيسية) إلى الافتراضي؟ لا يتغيّر أي شيء آخر.")):
            return
        uiprefs.reset(self.repo, getattr(self.win, "user", None))
        if self.win is not None and hasattr(self.win, "apply_ui_prefs"):
            self.win.apply_ui_prefs()
        say(self, T("أُعيد تخطيط الواجهة إلى الافتراضي."), False, "الإعدادات")

    def _recs(self):
        """توصيات حقيقية من حالة النظام الآن (نسخ احتياطي، أجهزة، قفل)."""
        from . import navroyal
        navroyal._clear(self.rec_host); out = []
        try:
            from .. import health
            age = health.last_backup_age_days()
            if age is None:
                out.append(("!", T("لا توجد نسخة احتياطية بعد"), T("أنشئ أول نسخة الآن لتكون بياناتك في أمان"), "#F59E0B", "نسخ الآن", lambda: self._go("backup")))
            elif age >= 3:
                out.append(("!", T("آخر نسخة احتياطية قبل %d يوم") % int(age), T("يُفضّل نسخة يومية"), "#F59E0B", "نسخ الآن", lambda: self._go("backup")))
            else:
                out.append(("✓", T("النسخ الاحتياطي حديث"), T("آخر نسخة اليوم") if age < 1 else T("قبل %d يوم") % int(age), "#10B981", "", None))
        except Exception:
            pass
        try:
            if int(self.repo.num_setting("idle_min", 15)) == 0:
                out.append(("!", T("القفل التلقائي معطّل"), T("فعّله حتى لا يبقى البرنامج مفتوحاً في غيابك"), "#3B82F6", "تفعيل", lambda: self.nav.setCurrentRow(self.keys.index("prefs"))))
            n = len(self.repo.devices())
            out.append(("✓", T("أجهزة البصمة: %d") % n, T("السحب التلقائي من «الأجهزة» ‹ «إعدادات الأجهزة»"), "#10B981", "", None) if n else
                       ("!", T("لا توجد أجهزة بصمة بعد"), T("أضف جهازاً من «أجهزة البصمة»"), "#3B82F6", "إضافة", lambda: self._go("devices")))
        except Exception:
            pass
        for r in out[:3]:
            self.rec_host.addWidget(self._rec_row(*r))

    def _kpis(self):
        if "overview" not in self.keys or self.keys.index("overview") not in self._built:
            return
        try:
            t0 = time.perf_counter(); self.repo.db.q("SELECT 1"); ms = (time.perf_counter() - t0) * 1000
            self.k_db.set(("SQL Server" if self.repo.db.kind == "mssql" else "SQLite") + " · %d ms" % max(1, round(ms)), "#10B981")
        except Exception:
            self.k_db.set(T("غير متصل"), "#DC2626")
        try:
            n = len(self.repo.devices()); self.k_dev.set(T("%d أجهزة") % n if n != 1 else T("جهاز واحد"), "#10B981" if n else "#3B82F6", "" if n else T("لا يوجد"))
        except Exception:
            self.k_dev.set("—")
        try:
            from .. import health
            age = health.last_backup_age_days()
            if age is None:
                self.k_bk.set(T("لا توجد نسخة"), "#DC2626")
            elif age < 1:
                self.k_bk.set(T("اليوم"), "#10B981")
            else:
                self.k_bk.set(T("قبل %d يوم") % int(age), "#B45309" if age < 7 else "#DC2626")
        except Exception:
            self.k_bk.set("—")
        try:
            info = getattr(getattr(self.win, "lc", None), "info", None) or {}
            exp = info.get("exp")
            self.k_lic.set(T("دائم") if not exp else str(exp)[:10], "#C99A2E", T("فعّال"))
        except Exception:
            self.k_lic.set("—", "#C99A2E", "")
        from .app import VERSION
        self.k_ver.set(__import__("zkdesk.verinfo", fromlist=["display"]).display(VERSION), "#3B82F6", T("الإصدار الحالي"))
        try:
            self._recs()
        except Exception:
            import logging
            logging.getLogger(__name__).exception("settings recommendations")


def _SEARCHABLE():
    from .setfin import FinRow, RepItem
    return (SetCard, LinkTile, FinRow, RepItem)


def _lang():
    from .. import i18n
    return i18n.get_lang()
