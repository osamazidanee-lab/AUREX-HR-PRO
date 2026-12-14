# -*- coding: utf-8 -*-
"""100.35.0 — مركز الإعدادات الجديد (التصاميم ٨ و٢٣): شريط كحلي فيه بحث، قائمة جانبية بأيقونات وشرح وعدّاد «المفعّل/الكل»،
بطاقات أرقام سريعة، وكل إعداد ببطاقة فيها مفتاح تشغيل/إطفاء واضح ✓ وحالته مكتوبة «مفعّل/مطفي»، وشريط «عندك تغييرات مش محفوظة»."""
import time

from PySide6.QtCore import QSize, Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QListWidget, QListWidgetItem,
                               QPushButton, QScrollArea, QSpinBox, QStackedWidget, QVBoxLayout, QWidget)

from ..i18n import T
from . import theme
from .empui import Switch

SECTIONS = (("appearance", "🎨", "المظهر والألوان", "نهاري، ليلي، التصاميم"),
            ("prefs", "🧩", "تفضيلات البرنامج", "الخط، القفل، الصفحة الأولى"),
            ("alerts", "🔔", "الإشعارات والتنبيهات", "الصوت، التذكير، التأخير"),
            ("company", "🏢", "الشركة والتقارير", "الشعار، الترويسة، الطابعة"),
            ("payroll", "💰", "الرواتب", "القواعد، الإقفال، الزيادات"),
            ("sql", "🗄", "قاعدة البيانات", "SQL Server، النسخ"),
            ("health", "🩺", "الفحص والصيانة", "فحص الشبكة والسرعة وإصلاح"),
            ("security", "🛡", "المستخدمون والأمان", "الصلاحيات، السجل، الترخيص"),
            ("devices", "🔌", "الأجهزة والربط", "السحب، الجوال، تيليجرام"),
            ("about", "ℹ️", "عن البرنامج", "الإصدار والتحديث"))

LINKS = {"company": ("company", "reportdesign", "contactus"),
         "payroll": ("rules", "payclose", "raises", "ledger", "loans", "eos"),
         "sql": ("sqlserver", "dbsettings", "backup", "network"),
         "health": ("health", "status", "update"),
         "security": ("users", "audit", "license", "tamper"),
         "devices": ("devices", "doors", "mobile", "appctl", "auto", "bcast"),
         "about": ("guide", "help", "contactus")}


def _flat(t):
    out = []
    for x in t:
        out.extend(_flat(x) if isinstance(x, tuple) else [x])
    return out


def _dark():
    return bool(getattr(theme, "DARK", False))


# ---------------------------------------------------------------- بطاقة إعداد واحد
class SetCard(QFrame):
    """أيقونة + عنوان + شرح، وعلى الطرف الثاني (أداة اختيارية) + «مفعّل/مطفي» + المفتاح. لونها أخضر فاتح لما يكون الإعداد شغّال."""
    def __init__(self, emoji, title, sub, switch=None, extra=None):
        super().__init__(); self.setObjectName("setcard"); self.sw = switch; self.title_, self.sub_ = T(title), T(sub)
        h = QHBoxLayout(self); h.setContentsMargins(16, 12, 16, 12); h.setSpacing(12)
        ic = QLabel(emoji); ic.setFixedSize(44, 44); ic.setAlignment(Qt.AlignCenter); ic.setObjectName("setic")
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
            self.state.setText(T("مفعّل") if on else T("مطفي"))
            self.state.setStyleSheet("border-radius:10px;padding:3px 10px;font-weight:900;font-size:12px;%s" %
                                     ("background:#DCFCE7;color:#15803D" if on else "background:#F1F5F9;color:#64748B"))

    def matches(self, q):
        return not q or q in self.title_.casefold() or q in self.sub_.casefold()


def _section_title(text):
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(4, 10, 4, 2)
    lb = QLabel(T(text)); lb.setStyleSheet("color:#B45309;font-weight:900;font-size:14px;background:transparent"); h.addWidget(lb)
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
        ("الأمان والإغلاق", [SetCard("🔒", "قفل تلقائي", "بيقفل البرنامج إذا ما في حركة", p.idle_sw, p.idle),
                             SetCard("❓", "اسأل قبل الإغلاق", "رسالة تأكيد لما تسكّر البرنامج", p.confirm),
                             SetCard("💾", "نسخة احتياطية عند الإغلاق", "بتنحفظ نسخة تلقائياً كل ما تسكّر", p.bk),
                             SetCard("🖥", "يشتغل مع ويندوز وبالخلفية", "مهم للسيرفر: السحب والجوال وتيليجرام بيضلوا شغّالين", p.bgm)]),
        ("الواجهة", [SetCard("✨", "حركات الواجهة", "أطفيها إذا الجهاز بطيء (وضع الأداء)", p.anim),
                     SetCard("🕐", "ساعة 12 ساعة", "ص / م بدل 24 ساعة", p.h12),
                     SetCard("🏠", "الصفحة الأولى", "بتفتح أول ما تدخل البرنامج", None, p.start),
                     SetCard("🔤", "حجم الخط والواجهة", "بيتطبّق بعد إعادة التشغيل", None, p.scale)]),
        ("التشغيل", [SetCard("🩺", "فحص النظام عند الفتح", "بيفحص الشبكة والقاعدة والأجهزة تلقائياً", p.hs),
                     SetCard("💱", "رمز العملة", "بيظهر جنب المبالغ بالكشوفات", None, p.cur)])]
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
    for lab, m in (("لا تكرّر", 0), ("كل ربع ساعة", 15), ("كل نص ساعة", 30), ("كل ساعة", 60), ("كل ساعتين", 120)):
        w.n_rep.addItem(T(lab), m)
    w.n_rep.setCurrentIndex(max(0, w.n_rep.findData(int(g(repo, "notif_repeat") or 0))))
    test = QPushButton("🔊 " + T("جرّب")); test.setCursor(Qt.PointingHandCursor); test.clicked.connect(lambda: notify.play_sound(repo))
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
    _sec(w, v, "الإشعارات على الشاشة", [SetCard("🔊", "صوت الإشعار", "صوت مع كل إشعار جديد (إلا بساعات الهدوء)", w.n_sound, test),
                       SetCard("🔔", "الجرس بيضوي", "الجرس فوق بيضل يضوي لحد ما تضغط «شفته»", w.n_glow),
                       SetCard("🌙", "مين ما عنده دوام بكرة", "تذكير يومي بالإجازات والراحات", w.n_tmr, w.n_at),
                       SetCard("🔁", "إذا ما شفته، ذكّرني", "تكرار الإشعار لحد ما تشوفه", None, w.n_rep),
                       SetCard("🤫", "ساعات الهدوء", "الإشعار بيوصل بدون صوت", w.n_quiet, qbox)])
    _sec(w, v, "التنبيهات التلقائية (فحص النظام كل نص ساعة)", spins + [SetCard("✋", "توقف جهاز بصمة", "نبّهني إذا جهاز ما ردّ", w.dev),
                                                                     SetCard("✈️", "إرسال لتيليجرام المدير", "من إعدادات «تقارير آلية»", w.tg)])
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
    def __init__(self, emoji, title, sub):
        super().__init__(); self.setAttribute(Qt.WA_TransparentForMouseEvents)
        h = QHBoxLayout(self); h.setContentsMargins(10, 8, 10, 8); h.setSpacing(10)
        self.ic = QLabel(emoji); self.ic.setFixedWidth(30); self.ic.setStyleSheet("font-size:20px;background:transparent")
        tv = QVBoxLayout(); tv.setSpacing(0)
        self.t = QLabel(T(title)); self.s = QLabel(T(sub)); tv.addWidget(self.t); tv.addWidget(self.s)
        self.cnt = QLabel(""); self.cnt.setAlignment(Qt.AlignCenter); self.cnt.setMinimumWidth(40)
        h.addWidget(self.ic); h.addLayout(tv, 1); h.addWidget(self.cnt)
        for x in (self, self.ic, self.t, self.s, self.cnt):
            x.setProperty("royal_fixed", True)               # ألوانها محسوبة للوضعين (_dark)
        self.set_sel(False)

    def set_sel(self, sel):
        dk = _dark()
        fg = "#FFFFFF" if sel else ("#F1F5F9" if dk else "#0F172A")
        sub = "#F3D98B" if sel else "#94A3B8" if dk else "#64748B"
        self.t.setStyleSheet("font-size:14.5px;font-weight:900;color:%s;background:transparent" % fg)
        self.s.setStyleSheet("font-size:11.5px;font-weight:700;color:%s;background:transparent" % sub)
        self.cnt.setStyleSheet("border-radius:9px;padding:2px 7px;font-weight:900;font-size:11px;%s" %
                               ("background:#F3D98B;color:#0B1430" if sel else "background:#DCFCE7;color:#15803D"))

    def set_count(self, on, total):
        self.cnt.setText("%d/%d" % (on, total) if total else ""); self.cnt.setVisible(bool(total))


def _ver_brand(version, size=0):
    """رقم الإصدار و«IT-OSAMA ZIDAN» بجانبه بذهبي لوحة الألوان (100.35.3)."""
    from .app import BRAND
    return "%s <span style='color:%s;%s'>· %s</span>" % (version, theme.ink(theme.PAL[2]), "font-size:%dpx" % size if size else "", BRAND)


class KpiTile(QFrame):
    def __init__(self, emoji, cap):
        super().__init__(); self.setObjectName("kpitile")
        h = QHBoxLayout(self); h.setContentsMargins(16, 12, 16, 12)
        ic = QLabel(emoji); ic.setStyleSheet("font-size:26px;background:transparent"); h.addWidget(ic)
        v = QVBoxLayout(); v.setSpacing(0)
        self.val = QLabel("…"); self.val.setStyleSheet("font-size:20px;font-weight:900;background:transparent")
        c = QLabel(T(cap)); c.setStyleSheet("font-size:12px;font-weight:700;color:#64748B;background:transparent")
        v.addWidget(self.val); v.addWidget(c); h.addLayout(v, 1)
        dk = _dark()
        self.setStyleSheet("QFrame#kpitile{background:%s;border:1px solid %s;border-radius:18px}" %
                           (("rgba(255,255,255,22)", "rgba(255,255,255,60)") if dk else ("#FFFFFF", "#E2E8F0")))

    def set(self, text, color=""):
        self.val.setText(text)
        self.val.setStyleSheet("font-size:20px;font-weight:900;background:transparent;%s" % ("color:%s" % color if color else ""))


class LinkTile(QPushButton):
    def __init__(self, title, sub, ic):
        super().__init__(); self.setCursor(Qt.PointingHandCursor); self.setMinimumHeight(74); self.setObjectName("linktile")
        self.title_, self.sub_ = title, sub
        h = QHBoxLayout(self); h.setContentsMargins(14, 10, 14, 10); h.setSpacing(12)
        il = QLabel(); il.setPixmap(theme.lux(ic, 38).pixmap(38, 38)); il.setAttribute(Qt.WA_TransparentForMouseEvents); h.addWidget(il)
        tv = QVBoxLayout(); tv.setSpacing(1)
        dk = _dark()
        t = QLabel(title); t.setStyleSheet("font-size:14.5px;font-weight:900;background:transparent;color:%s" % ("#F1F5F9" if dk else "#0F172A"))
        s = QLabel(sub); s.setStyleSheet("font-size:11.5px;font-weight:700;color:#64748B;background:transparent"); s.setWordWrap(True)
        for x in (t, s):
            x.setAttribute(Qt.WA_TransparentForMouseEvents); tv.addWidget(x)
        h.addLayout(tv, 1)
        ar = QLabel("‹"); ar.setStyleSheet("font-size:22px;font-weight:900;color:#B45309;background:transparent"); ar.setAttribute(Qt.WA_TransparentForMouseEvents)
        h.addWidget(ar)
        self.setStyleSheet("QPushButton#linktile{background:%s;border:1px solid %s;border-radius:18px;text-align:right}"
                           "QPushButton#linktile:hover{border:1.5px solid #C99A2E}QPushButton#linktile:disabled{background:transparent}" %
                           (("rgba(255,255,255,22)", "rgba(255,255,255,60)") if dk else ("#FFFFFF", "#E2E8F0")))

    def matches(self, q):
        return not q or q in self.title_.casefold() or q in self.sub_.casefold()


# ---------------------------------------------------------------- الجسم الكامل (للنافذة وللصفحة)
class SettingsBody(QWidget):
    def __init__(self, win, repo, start="appearance", go=None):
        super().__init__(); self.win, self.repo, self._go_cb = win, repo, go
        root = QVBoxLayout(self); root.setContentsMargins(0, 0, 0, 0); root.setSpacing(12)
        # ---- الشريط الكحلي
        hdr = QFrame(); hdr.setObjectName("sethdr")
        hdr.setStyleSheet("QFrame#sethdr{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0B1430,stop:.7 #1E2B5E,stop:1 #6B4E16);border-radius:20px}"
                          "QLabel{background:transparent}")
        hh = QHBoxLayout(hdr); hh.setContentsMargins(22, 14, 22, 14)
        ic = QLabel("⚙️"); ic.setStyleSheet("font-size:30px"); hh.addWidget(ic)
        tv = QVBoxLayout(); tv.setSpacing(2)
        t = QLabel(T("مركز الإعدادات")); t.setStyleSheet("color:#FFFFFF;font-size:24px;font-weight:900")
        s = QLabel(T("كل إعداد بمفتاح تشغيل وإطفاء واضح · الأخضر ✓ = مفعّل")); s.setStyleSheet("color:#CBD5E1;font-size:12.5px;font-weight:700")
        tv.addWidget(t); tv.addWidget(s); hh.addLayout(tv, 1)
        self.q = QLineEdit(); self.q.setPlaceholderText("🔍  " + T("ابحث عن إعداد… مثلاً «قفل» أو «صوت»")); self.q.setMinimumWidth(380); self.q.setClearButtonEnabled(True)
        self.q.setStyleSheet("QLineEdit{background:#FFFFFF;color:#0F172A;border:none;border-radius:14px;padding:10px 14px;font-size:14px;font-weight:700}")
        self.q.textChanged.connect(self._search); hh.addWidget(self.q)
        root.addWidget(hdr)
        body = QHBoxLayout(); body.setSpacing(14); root.addLayout(body, 1)
        # ---- القائمة الجانبية
        self.nav = QListWidget(); self.nav.setObjectName("setnav2"); self.nav.setFixedWidth(300); self.nav.setSpacing(2)
        self.nav.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.nav.setProperty("no_scrollfx", True)
        dk = _dark()
        self.nav.setStyleSheet("QListWidget#setnav2{outline:0;border:1px solid %s;border-radius:20px;padding:8px;background:%s}"
                               "QListWidget#setnav2::item{border-radius:14px;margin:1px 0}"
                               "QListWidget#setnav2::item:hover{background:%s}"
                               "QListWidget#setnav2::item:selected{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0B1430,stop:.7 #1E2B5E,stop:1 #6B4E16)}" %
                               (("rgba(255,255,255,45)", "rgba(255,255,255,12)", "rgba(255,255,255,18)") if dk else ("#E2E8F0", "#FFFFFF", "#F8FAFC")))
        body.addWidget(self.nav)
        right = QVBoxLayout(); right.setSpacing(12); body.addLayout(right, 1)
        # ---- بطاقات الأرقام
        kp = QHBoxLayout(); kp.setSpacing(12)
        self.k_db, self.k_dev, self.k_bk, self.k_ver = KpiTile("🗄", "قاعدة البيانات"), KpiTile("✋", "أجهزة البصمة"), KpiTile("💾", "آخر نسخة احتياطية"), KpiTile("🏷", "الإصدار")
        for k in (self.k_db, self.k_dev, self.k_bk, self.k_ver):
            kp.addWidget(k, 1)
        right.addLayout(kp)
        self.stack = QStackedWidget(); right.addWidget(self.stack, 1)
        # ---- شريط التغييرات
        self.bar = QFrame(); self.bar.setObjectName("dirtybar")
        self.bar.setStyleSheet("QFrame#dirtybar{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0B1430,stop:1 #1E2B5E);border-radius:16px}"
                               "QLabel{background:transparent;color:#FFFFFF;font-weight:900;font-size:14px}")
        bh = QHBoxLayout(self.bar); bh.setContentsMargins(18, 10, 18, 10)
        self.bar_lbl = QLabel(); bh.addWidget(self.bar_lbl, 1)
        self.b_undo = QPushButton("↶  " + T("تراجع")); self.b_save = QPushButton("💾  " + T("حفظ التغييرات"))
        self.b_undo.setStyleSheet("QPushButton{background:transparent;color:#FFFFFF;border:1px solid rgba(255,255,255,80);border-radius:12px;padding:8px 18px;font-weight:900}")
        self.b_save.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none;border-radius:12px;padding:8px 20px;font-weight:900}")
        for b in (self.b_undo, self.b_save):
            b.setCursor(Qt.PointingHandCursor); bh.addWidget(b)
        self.b_undo.clicked.connect(self._undo); self.b_save.clicked.connect(self._save)
        self.bar.hide(); right.addWidget(self.bar)
        for x in [hdr, self.bar, self.nav] + hdr.findChildren(QWidget) + self.bar.findChildren(QWidget):
            x.setProperty("royal_fixed", True)               # الشريط الكحلي وشريط الحفظ نفس الشي بالليلي والنهاري
        # ---- الأقسام
        self.keys, self.rows, self.pages, self.prefs, self.alerts = [], [], [], None, None
        for key, emoji, title, sub in SECTIONS:
            it = QListWidgetItem(); it.setSizeHint(QSize(250, 60)); self.nav.addItem(it)
            row = NavRow(emoji, title, sub); self.nav.setItemWidget(it, row); self.rows.append(row); self.keys.append(key)
            w = self._build(key); self.pages.append(w)
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(w)
            sc.setStyleSheet("QScrollArea{background:transparent}QScrollArea>QWidget>QWidget{background:transparent}")
            self.stack.addWidget(sc)
            for cb in w.findChildren(QCheckBox):
                cb.toggled.connect(self._counts)
        self.nav.currentRowChanged.connect(self._sel)
        self.nav.setCurrentRow(self.keys.index(start) if start in self.keys else 0)
        self._counts()
        QTimer.singleShot(0, self._kpis)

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
        return self._links(k)

    def _links(self, k):
        from .app import SECTIONS as APP
        w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(10)
        title = next(t for kk, _e, t, _s in SECTIONS if kk == k)
        tiles = []
        for key in LINKS.get(k, ()):
            if key not in APP:
                continue
            t, ic, _c1, _c2, _perm, s = APP[key]
            b = LinkTile(T(t), T(s), ic)
            if self.win is not None and hasattr(self.win, "can_sec") and not self.win.can_sec(key):
                b.setEnabled(False); b.setToolTip(T("لا تملك صلاحية لهذا القسم"))
            b.clicked.connect(lambda _=False, kk=key: self._go(kk)); tiles.append(b)
        _sec(w, v, title, tiles)
        if k == "about":
            from .app import VERSION
            try:
                from zkapp import license as lic
                mid = lic.machine_id()
            except Exception:
                mid = "—"
            info = [("🏷", "الإصدار", _ver_brand(VERSION)), ("🖥", "رقم هذا الجهاز", mid),
                    ("🗄", "قاعدة البيانات", "SQL Server" if self.repo.db.kind == "mssql" else T("SQLite (مدمجة)")),
                    ("👨‍💻", "تطوير", "Osama Zidan IT & Communication Technology")]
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
        if ask(self, T("عندك تغييرات مش محفوظة بالتفضيلات. تسكّر بدون حفظ؟")):
            self._undo(); return True
        return False

    # ---------------------------------------------------------- تفاعل
    def _sel(self, i):
        self.stack.setCurrentIndex(i)
        for k, r in enumerate(self.rows):
            r.set_sel(k == i)

    def _counts(self, *_):
        for row, w in zip(self.rows, self.pages):
            cbs = [c for c in w.findChildren(QCheckBox)]
            row.set_count(sum(1 for c in cbs if c.isChecked()), len(cbs))

    def _eds(self):
        return [e for e in (self.prefs, self.alerts) if e is not None and hasattr(e, "saved")]

    def _n_changed(self, e):
        return sum(1 for x, y in zip(_flat(e.snapshot()), _flat(e.saved)) if x != y)

    def _dirty(self, *_):
        n = sum(self._n_changed(e) for e in self._eds())
        self.bar_lbl.setText("✏️  " + (T("عندك %d تغييرات مش محفوظة") % n)); self.bar.setVisible(n > 0)

    def _undo(self):
        for e in self._eds():
            e.restore(e.saved)
        self._dirty()

    def _save(self):
        """بنحفظ بس اللي تغيّر (ما بنرجّع قيم قديمة فوق تغييرات انعملت من مكان ثاني)."""
        from .pages import say
        msgs = []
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
        self._dirty()
        if msgs:
            say(self, T("تم الحفظ: ") + "، ".join(msgs) + (T(" — أعد تشغيل البرنامج ليتغيّر حجم الواجهة.") if restart else ""), False, "الإعدادات")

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
        for i, w in enumerate(self.pages):
            hit = False
            for c in w.findChildren(QWidget):
                if isinstance(c, (SetCard, LinkTile)):
                    ok = c.matches(q); c.setVisible(ok); hit = hit or ok
            for t, g, cards in getattr(w, "_secs", ()):
                vis = (not q) or any(c.matches(q) for c in cards)
                t.setVisible(vis); g.setVisible(vis)
            if q and hit and first is None:
                first = i
            self.nav.item(i).setHidden(bool(q) and not hit and not (q in self.rows[i].t.text().casefold()))
            if q and first is None and q in self.rows[i].t.text().casefold():
                first = i
        if first is not None and self.nav.item(self.nav.currentRow()).isHidden():
            self.nav.setCurrentRow(first)
        elif first is not None and q:
            cur = self.nav.currentRow()
            if not any(not c.isHidden() for c in self.pages[cur].findChildren(QWidget) if isinstance(c, (SetCard, LinkTile))):
                self.nav.setCurrentRow(first)

    def _kpis(self):
        try:
            t0 = time.perf_counter(); self.repo.db.q("SELECT 1"); ms = (time.perf_counter() - t0) * 1000
            self.k_db.set(("SQL Server" if self.repo.db.kind == "mssql" else "SQLite") + " · %d ms" % max(1, round(ms)), "#15803D")
        except Exception:
            self.k_db.set(T("غير متصل"), "#DC2626")
        try:
            n = len(self.repo.devices()); self.k_dev.set(T("%d أجهزة") % n if n != 1 else T("جهاز واحد"))
        except Exception:
            self.k_dev.set("—")
        try:
            from .. import health
            age = health.last_backup_age_days()
            if age is None:
                self.k_bk.set(T("ما في نسخة"), "#DC2626")
            elif age < 1:
                self.k_bk.set(T("اليوم"), "#15803D")
            else:
                self.k_bk.set(T("قبل %d يوم") % int(age), "#B45309" if age < 7 else "#DC2626")
        except Exception:
            self.k_bk.set("—")
        from .app import VERSION
        self.k_ver.set(_ver_brand(VERSION, 12))
