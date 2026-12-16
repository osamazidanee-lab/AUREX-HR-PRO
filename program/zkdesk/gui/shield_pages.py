"""100.24.0: صفحات جدار حماية AUREX وربط الجوالات (حسب التصميم المعتمد).

  - «جدار الحماية»: نظرة عامة (تفعيل وحماية بضغطة واحدة)، الإعدادات المتقدمة (قاعدة الحظر، كود التحقق، جدار ويندوز،
    المايكروتك، العناوين الموثوقة)، السجل والحظر، وجدار كل جهاز.
  - «ربط جوال الموظف»: شاشة كاملة لكل الموظفين — رمز QR + كود تحقق من 8 أحرف + ما يُفتح له.
  - «ربط جوال المدير»: لحسابات مستخدمي البرنامج — الرمز + الكود + كلمة سر الحساب + موافقة المالك.
"""
import csv, json
from datetime import datetime
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton,
                               QRadioButton, QScrollArea, QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)
from .. import appctl, extaccess, netlink, netsys, shield as SH
from ..i18n import T, get_lang
from . import glassui, theme
from .pages import Page, ask, icon_btn, run_bg, say

NAVY, GOLD, GOLD2, IVORY = "#0B1530", "#C9A24A", "#E3C77F", "#FFFBF0"
KIND_ICON = {"sig": "✍️", "replay": "🔁", "unsigned": "✉️", "pair": "🔢", "vcode": "🔑", "pin": "🔑", "app": "📵", "login": "🔒", "qr": "🔳",
             "flood": "🌊", "trap": "🪤", "scan": "📡", "manual": "⛔", "other": "⚠️", "port": "🚪", "unban": "🔓", "expire": "⌛", "link": "🔗",
             "policy": "🧱", "access": "🌐"}
FILTERS = [("all", "الكل"), ("ban", "⛔ الحظر"), ("try", "⚠️ المحاولات"), ("port", "🚪 البورتات"), ("link", "🔗 التفعيل والربط"), ("policy", "🧱 جدار الأجهزة")]


# ------------------------------------------------------------------ أدوات مشتركة
def qr_pixmap(payload, size=200):
    try:
        import qrcode
        qr = qrcode.QRCode(border=2); qr.add_data(payload); qr.make(fit=True)
        mat = qr.get_matrix(); n = len(mat); scale = max(1, size // n); s = n * scale
        img = QImage(s, s, QImage.Format_RGB32); img.fill(QColor("white"))
        p = QPainter(img); p.setPen(Qt.NoPen); p.setBrush(QColor(NAVY))
        for y, row in enumerate(mat):
            for x, dark in enumerate(row):
                if dark:
                    p.drawRect(x * scale, y * scale, scale, scale)
        p.end(); return QPixmap.fromImage(img)
    except Exception:
        return None



def seen_rtt(d):
    """100.36.0: آخر ظهور + سرعة اتصال الجوال (زمن آخر طلب بالمللي ثانية)."""
    t = d.get("last_seen") or "—"
    r = d.get("rtt")
    return "%s  ·  ⚡ %d ms" % (t, r) if isinstance(r, int) and r > 0 else t

class CodeBox(QFrame):
    """كود التحقق بخانات كبيرة: K7M2 - Q9XT (كحلي وذهبي)."""
    def __init__(self, big=True):
        super().__init__(); self.setLayoutDirection(Qt.LeftToRight)
        h = QHBoxLayout(self); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6); h.addStretch()
        self.cells = []; w, fs = (50, 30) if big else (40, 24)
        for i in range(8):
            if i == 4:
                d = QLabel("—"); d.setStyleSheet("color:%s;font-weight:900;font-size:%dpx" % (GOLD, fs - 6)); h.addWidget(d)
            c = QLabel("•"); c.setAlignment(Qt.AlignCenter); c.setFixedSize(w, int(w * 1.25))
            c.setStyleSheet("background:%s;color:%s;border:2px solid %s;border-radius:12px;font:900 %dpx 'Consolas';" % (NAVY, GOLD2, GOLD, fs))
            h.addWidget(c); self.cells.append(c)
        h.addStretch(); self.code = ""; self.hidden = False

    def set(self, code):
        self.code = code or ""; self.show_code()

    def show_code(self):
        for i, c in enumerate(self.cells):
            c.setText("•" if (self.hidden or not self.code) else self.code[i])

    def toggle(self):
        self.hidden = not self.hidden; self.show_code()


def arrow():
    """سهم «الطريق» بين الطبقات: لليسار بالعربي ولليمين بالإنجليزي (الاتجاه ينقلب مع الواجهة)."""
    return "➡" if get_lang() == "en" else "⬅"


def chip(text, fg="#1F7A55", bg="#E3F4EC"):
    l = QLabel(T(text)); l.setStyleSheet("background:%s;color:%s;border-radius:10px;padding:3px 10px;font-weight:800;font-size:12px" % (bg, fg)); return l


def set_chip(l, text, kind="ok"):
    fg, bg = {"ok": ("#1F7A55", "#E3F4EC"), "warn": ("#7D5C0E", "#FBF1D6"), "bad": ("#C0362C", "#FDECEC"), "info": ("#2F5FA8", "#E4EEFB"),
              "gray": ("#4B5563", "#EEF0F3"), "navy": (GOLD2, NAVY)}[kind]
    l.setText(T(text)); l.setStyleSheet("background:%s;color:%s;border-radius:10px;padding:3px 10px;font-weight:800;font-size:12px" % (bg, fg))


def row_item(icon, text, sub=""):
    w = QWidget(); h = QHBoxLayout(w); h.setContentsMargins(2, 4, 2, 4); h.setSpacing(10)
    ic = QLabel(icon); ic.setFixedSize(34, 34); ic.setAlignment(Qt.AlignCenter); ic.setStyleSheet("background:#F4EEDD;border-radius:10px;font-size:17px"); h.addWidget(ic)
    col = QVBoxLayout(); col.setSpacing(0)
    t = QLabel(T(text)); t.setWordWrap(True); t.setStyleSheet("font-weight:700;font-size:13px;background:transparent"); col.addWidget(t)
    if sub:
        s = QLabel(T(sub)); s.setWordWrap(True); s.setStyleSheet("color:#5F6577;font-size:11.5px;background:transparent"); col.addWidget(s)
    h.addLayout(col, 1)
    return w, t


def toggle(text, key, repo, dflt="1"):
    c = QCheckBox(T(text)); c.setChecked(repo.setting(key, dflt) == dflt if dflt == "1" else repo.setting(key, dflt) == "1"); c._key = key
    c.setStyleSheet("QCheckBox{font-weight:700;font-size:13px;spacing:10px}QCheckBox::indicator{width:42px;height:22px}")
    return c


def stepper(names):
    f = QFrame(); h = QHBoxLayout(f); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6); labs = []
    for i, (t, sub) in enumerate(names, 1):
        l = QLabel(); l.setTextFormat(Qt.RichText); l.setMinimumHeight(46); h.addWidget(l, 1); labs.append((l, t, sub, i))
    f._labs = labs

    def setp(cur):
        for l, t, sub, i in labs:
            st = "done" if i < cur else ("cur" if i == cur else "todo")
            bg, bd, nb, nf = {"done": ("#F2FBF6", "#BFE3D1", "#1F7A55", "#fff"), "cur": (IVORY, GOLD, GOLD, NAVY), "todo": ("#FFFFFF", "#E5DFD0", "#EEF0F3", "#4B5563")}[st]
            mark = "✓" if st == "done" else str(i)
            l.setText("<table><tr><td valign=middle><span style='background:%s;color:%s;font-weight:900;font-size:14px'>&nbsp;%s&nbsp;</span></td>"
                      "<td>&nbsp;<b style='font-size:13px'>%s</b><br>&nbsp;<span style='color:#5F6577;font-size:11px'>%s</span></td></tr></table>" % (nb, nf, mark, T(t), T(sub)))
            l.setStyleSheet("QLabel{background:%s;border:%dpx solid %s;border-radius:14px;padding:4px 8px}" % (bg, 2 if st == "cur" else 1, bd))
    f.set = setp; setp(1)
    return f


def make_tbl(heads, stretch=None):
    """stretch: أعمدة تتمدد (والباقي على قدر محتواه) — بلا تمرير أفقي."""
    t = QTableWidget(0, len(heads)); t.setHorizontalHeaderLabels([T(h) for h in heads]); t.verticalHeader().hide()
    t.setEditTriggers(QAbstractItemView.NoEditTriggers); t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setSelectionMode(QAbstractItemView.SingleSelection)
    hh = t.horizontalHeader(); st = set(stretch if stretch is not None else [len(heads) - 1])
    for i in range(len(heads)):
        hh.setSectionResizeMode(i, QHeaderView.Stretch if i in st else QHeaderView.ResizeToContents)
    t.setWordWrap(True); t.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); t.setTextElideMode(Qt.ElideNone)
    glassui.table_style(t); return t


def put_rows(t, rows, data=None):
    t.setRowCount(len(rows))
    for i, r in enumerate(rows):
        for j, v in enumerate(r):
            it = QTableWidgetItem(str(v)); t.setItem(i, j, it)
            if data is not None and j == 0:
                it.setData(Qt.UserRole, data[i])
    t.resizeRowsToContents()


def sel_data(t):
    rows = t.selectionModel().selectedRows() if t.selectionModel() else []
    r = rows[0].row() if rows else t.currentRow(); it = t.item(r, 0) if r >= 0 else None
    return it.data(Qt.UserRole) if it else None


class _Base(Page):
    def srv(self):
        return getattr(self.win, "mobile", None) if self.win else None

    def state(self):
        s = self.srv()
        if s:
            return s.state
        from .. import mobile
        return mobile.State(self.repo)

    def shield(self):
        return self.state().shield

    def _tabs(self, names, builders):
        """تبويبات أعلى الشاشة: كل تبويب صفحة. builders: دوال تبني محتوى كل تبويب (أو QLayout جاهز)."""
        tabs = QHBoxLayout(); self.tabbtn = []; grp = QButtonGroup(self)
        for i, t in enumerate(names):
            b = QPushButton(T(t)); b.setCheckable(True); b.setMinimumHeight(40); grp.addButton(b)
            b.setStyleSheet("QPushButton{background:#fff;border:1px solid #E3D3A6;border-radius:12px;padding:6px 18px;font-weight:800;font-size:13.5px;color:%s}"
                            "QPushButton:checked{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #F2DC9C,stop:1 %s);color:%s;border:none}" % (NAVY, GOLD, NAVY))
            b.clicked.connect(lambda _=False, k=i: self.go(k)); tabs.addWidget(b); self.tabbtn.append(b)
        tabs.addStretch(); self.v.addLayout(tabs)
        self.stack = QStackedWidget(); self.v.addWidget(self.stack, 1)
        for build in builders:
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QScrollArea.NoFrame); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            body = QWidget(); bv = QVBoxLayout(body); bv.setContentsMargins(0, 0, 0, 0); bv.setSpacing(12)
            if callable(build):
                build(bv); bv.addStretch()
            else:
                bv.addLayout(build, 1)
            sc.setWidget(body); self.stack.addWidget(sc)
        self.tabbtn[0].setChecked(True)

    def go(self, k):
        self.tabbtn[k].setChecked(True); self.stack.setCurrentIndex(k)

    def ready(self):
        s = self.srv()
        if self.repo.setting("mobile_enabled", "0") != "1" or not s or not s.httpd:
            say(self, "فعّل «ربط الجوال» واحفظ أولاً (خادم الجوال لا يعمل على هذا الجهاز).", True, "ربط الجوال"); return None
        return s


# ================================================================== جدار الحماية
class ShieldPage(_Base):
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "جدار الحماية", "الفتح والإغلاق والحظر والسجل — من داخل البرنامج")
        self.win = win; self._head.hide(); self.v.setSpacing(10)
        self.v.addWidget(glassui.banner("🛡 جدار حماية AUREX", "كل الفتح والإغلاق على جدار الحماية يتم من هنا — أي محاولة اختراق تُسجَّل مع سببها، ويُحظر العنوان بعد 3 محاولات", "shield"))
        tabs = QHBoxLayout(); self.tabbtn = []; grp = QButtonGroup(self)
        for i, t in enumerate(("👁  نظرة عامة", "⚙️  الإعدادات المتقدمة", "📋  السجل والحظر", "🧱  جدار الأجهزة")):
            b = QPushButton(T(t)); b.setCheckable(True); b.setObjectName("seg"); b.setMinimumHeight(40); grp.addButton(b)
            b.setStyleSheet("QPushButton{background:#fff;border:1px solid #E3D3A6;border-radius:12px;padding:6px 18px;font-weight:800;font-size:13.5px;color:%s}"
                            "QPushButton:checked{background:qlineargradient(x1:0,y1:0,x2:0,y2:1,stop:0 #F2DC9C,stop:1 %s);color:%s;border:none}" % (NAVY, GOLD, NAVY))
            b.clicked.connect(lambda _=False, k=i: self.go(k)); tabs.addWidget(b); self.tabbtn.append(b)
        tabs.addStretch(); self.v.addLayout(tabs)
        self.stack = QStackedWidget(); self.v.addWidget(self.stack, 1)
        for build in (self._overview, self._settings, self._logtab, self._devtab):
            sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QScrollArea.NoFrame); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
            body = QWidget(); bv = QVBoxLayout(body); bv.setContentsMargins(0, 0, 0, 0); bv.setSpacing(12); build(bv); bv.addStretch(); sc.setWidget(body)
            self.stack.addWidget(sc)
        self.go(0)
        self.timer = QTimer(self); self.timer.timeout.connect(self.tick); self.timer.start(4000)

    def go(self, k):
        self.tabbtn[k].setChecked(True); self.stack.setCurrentIndex(k); self.refresh()

    # ------------------------------------------------------------ نظرة عامة
    def _overview(self, bv):
        kr = QHBoxLayout(); kr.setSpacing(10); bv.addLayout(kr)
        self.k_try = glassui.Stat("ban", "محاولة اختراق اليوم", "#C0362C"); self.k_ban = glassui.Stat("lock", "عنوان IP محظور الآن", "#9A7212")
        self.k_port = glassui.Stat("shield", "بورت خطِر مغلق", NAVY); self.k_dev = glassui.Stat("phone", "جوال مرتبط وموثوق", "#1F7A55")
        for w in (self.k_try, self.k_ban, self.k_port, self.k_dev):
            kr.addWidget(w, 1)
        top = QHBoxLayout(); top.setSpacing(12); bv.addLayout(top)
        f, v = glassui.section("🌐 الجوالات من خارج الشركة", None, "التجهيز والبورتات والمايكروتك كلها في «ربط جوال المدير» ← ① الاتصال")
        f.setStyleSheet(f.styleSheet() + "QFrame#gsec{border:2px solid %s}" % GOLD)
        hh = QHBoxLayout(); self.ext_chip = chip("…"); hh.addWidget(self.ext_chip); hh.addStretch(); v.addLayout(hh)
        self.addr_l = QLabel(""); self.addr_l.setTextFormat(Qt.RichText); self.addr_l.setStyleSheet("font-size:15px"); v.addWidget(self.addr_l)
        bb = QHBoxLayout()
        bb.addWidget(icon_btn("🌐 تجهيز الاتصال والبورتات", lambda: self.win.open("mgrlink") if self.win else None, "power", "", "", primary=True))
        bb.addWidget(icon_btn("🔗 ربط جوال موظف", lambda: self.win.open("emplink") if self.win else None, "phone", "", "")); bb.addStretch(); v.addLayout(bb)
        top.addWidget(f, 1)

        f2, v2 = glassui.section("🛡 طبقات الحماية — طريق الطلب من الجوال حتى السيرفر", None, "كل طبقة تحمي لوحدها، وأي فشل يُسجَّل")
        fl = QHBoxLayout(); fl.setSpacing(4); self.layer_l = {}
        nodes = [("phone", "📱", "جوال الموظف / المدير", "مرتبط بموافقتك\nمفتاح خاص بكل جوال"), ("net", "🌐", "الإنترنت", "اتصال مشفّر TLS\nبصمة شهادة مثبّتة"),
                 ("mt", "📶", "المايكروتك", "قائمة حظر · فخ\nكشف الفحص · حد الاتصالات"), ("win", "🧱", "جدار ويندوز", "بورت البرنامج فقط مفتوح\nRDP · SMB · SQL مغلقة"),
                 ("srv", "🖥", "خادم AUREX", "توقيع كل طلب · منع التكرار\n3 محاولات = حظر")]
        for i, (k, ic, t, sub) in enumerate(nodes):
            n = QFrame(); n.setStyleSheet("QFrame{background:%s;border:1.5px solid #E3D3A6;border-radius:16px}QLabel{background:transparent;border:none}" % ("#FFFFFF" if i < 2 else IVORY))
            nv = QVBoxLayout(n); nv.setSpacing(2)
            a = QLabel(ic); a.setAlignment(Qt.AlignCenter); a.setStyleSheet("font-size:28px"); nv.addWidget(a)
            b = QLabel(T(t)); b.setAlignment(Qt.AlignCenter); b.setWordWrap(True); b.setStyleSheet("font-weight:900;font-size:13.5px"); nv.addWidget(b)
            c = QLabel(T(sub)); c.setAlignment(Qt.AlignCenter); c.setWordWrap(True); c.setStyleSheet("color:#5F6577;font-size:11.5px"); nv.addWidget(c)
            s = QLabel("…"); s.setAlignment(Qt.AlignCenter); s.setWordWrap(True); s.setStyleSheet("color:#1F7A55;font-weight:800;font-size:11.5px"); nv.addWidget(s); self.layer_l[k] = s
            n.setMinimumWidth(0); from PySide6.QtWidgets import QSizePolicy as _SP; n.setSizePolicy(_SP.Ignored, _SP.Preferred)
            fl.addWidget(n, 1)
            if i < len(nodes) - 1:
                ar = QLabel(arrow()); ar.setFixedWidth(22); ar.setStyleSheet("color:%s;font-size:18px" % GOLD); fl.addWidget(ar)
        v2.addLayout(fl); bv.addWidget(f2)

        bot = QHBoxLayout(); bot.setSpacing(12); bv.addLayout(bot)
        f4, v4 = glassui.section("⚠️ آخر الأحداث", None)
        self.recent = QListWidget(); self.recent.setStyleSheet("QListWidget{background:transparent;border:none}QListWidget::item{border-bottom:1px dashed #E5DFD0;padding:6px}")
        self.recent.setMinimumHeight(230); v4.addWidget(self.recent)
        v4.addWidget(icon_btn("📋 كل السجل", lambda: self.go(2), "list", "", "")); bot.addWidget(f4, 1)

    # ------------------------------------------------------------ الإعدادات المتقدمة
    def _settings(self, bv):
        r = self.repo
        row = QHBoxLayout(); row.setSpacing(12); bv.addLayout(row)
        f, v = glassui.section("⛔ قاعدة الحظر التلقائي", None)
        h = QHBoxLayout(); h.addWidget(QLabel(T("احظر العنوان بعد")))
        self.s_max = QSpinBox(); self.s_max.setRange(1, 20); self.s_max.setStyleSheet("font-size:16px;font-weight:900"); h.addWidget(self.s_max)
        h.addWidget(QLabel(T("محاولات خاطئة خلال"))); self.s_win = QSpinBox(); self.s_win.setRange(1, 1440); self.s_win.setSuffix(T(" دقيقة")); h.addWidget(self.s_win); h.addStretch(); v.addLayout(h)
        esc = QLabel(T("مدة الحظر تتصاعد تلقائياً إذا رجع نفس العنوان:  ① 24 ساعة  ⬅  ② 7 أيام  ⬅  ③ 30 يوماً  ⬅  ④ دائم"))
        esc.setStyleSheet("background:%s;border:1px solid #E3D3A6;border-radius:12px;padding:8px;font-weight:800" % IVORY); esc.setWordWrap(True); v.addWidget(esc)
        self.t_on = toggle("🛡 تشغيل جدار حماية AUREX", "shield_on", r); self.t_lan = toggle("📶 لا تحظر أجهزة شبكة الشركة الداخلية أبداً", "shield_lan_safe", r)
        self.t_win = toggle("🧱 أضف الحظر إلى جدار ويندوز", "shield_win", r); self.t_mt = toggle("📡 أرسل الحظر إلى المايكروتك (قبل أن يصل للسيرفر)", "shield_mt", r, "0")
        self.t_note = toggle("✈️ أشعرني على تيليجرام وجوال المدير عند كل حظر", "shield_notify", r)
        for w in (self.t_on, self.t_lan, self.t_win, self.t_mt, self.t_note):
            v.addWidget(w)
        wl = QHBoxLayout(); wl.addWidget(QLabel(T("⭐ عناوين موثوقة لا تُحظر:"))); self.s_wl = QLineEdit(); self.s_wl.setLayoutDirection(Qt.LeftToRight)
        self.s_wl.setPlaceholderText("37.8.0.0/16, 82.213.47.115"); wl.addWidget(self.s_wl, 1); v.addLayout(wl)
        row.addWidget(f, 1)

        f2, v2 = glassui.section("🔑 كود التحقق عند ربط الجوال (8 أحرف)", None)
        info = QLabel(T("رمز QR وحده لا يكفي: بعد مسحه يطلب التطبيق كوداً من 8 أحرف يظهر على شاشة البرنامج ويُعطى للموظف شفهياً. "
                        "صالح لمرة واحدة، و3 أخطاء = يُلغى الكود ويُحظر العنوان."))
        info.setWordWrap(True); info.setObjectName("hint"); v2.addWidget(info)
        self.t_vc = toggle("🔑 كود التحقق إلزامي للربط من خارج الشركة", "pair_vcode", r); self.t_vcl = toggle("📶 إلزامي أيضاً داخل الشركة", "pair_vcode_lan", r)
        self.t_acc = toggle("🔒 جوال المدير: كلمة سر حسابه في البرنامج (طبقة ثالثة)", "mgr_pair_account", r)
        self.t_one = toggle("📱 جوال واحد لكل موظف (الربط الجديد يلغي القديم)", "emp_one_phone", r)
        self.t_idle = toggle("⏳ فصل جوال المدير إذا لم يُستخدم 30 يوماً", "mgr_idle_unlink", r, "0")
        for w in (self.t_vc, self.t_vcl, self.t_acc, self.t_one, self.t_idle):
            v2.addWidget(w)
        h2 = QHBoxLayout(); h2.addWidget(QLabel(T("صلاحية كود جوال المدير:"))); self.s_mttl = QSpinBox(); self.s_mttl.setRange(1, 10); self.s_mttl.setSuffix(T(" دقائق")); h2.addWidget(self.s_mttl); h2.addStretch(); v2.addLayout(h2)
        sv = QHBoxLayout(); sv.addStretch(); sv.addWidget(icon_btn("حفظ الإعدادات", self.save_settings, "save", "", "", perm="automation", primary=True)); v2.addLayout(sv)
        row.addWidget(f2, 1)

        row2 = QHBoxLayout(); row2.setSpacing(12); bv.addLayout(row2)
        f3, v3 = glassui.section("🧱 جدار حماية ويندوز — يُدار من البرنامج", None, "يحتاج تشغيل البرنامج كمسؤول")
        self.win_t = make_tbl(["", "القاعدة", "البورت", "الحالة", "السبب"], [4]); self.win_t.setMinimumHeight(260); v3.addWidget(self.win_t)
        wb = QHBoxLayout()
        wb.addWidget(icon_btn("✓ تطبيق القواعد", self.win_apply, "check", "", "", perm="automation", primary=True))
        wb.addWidget(icon_btn("فحص الآن", self.win_check, "refresh", "", "")); wb.addWidget(icon_btn("إزالة قواعد AUREX", self.win_remove, "trash", "", "", perm="automation"))
        wb.addStretch(); v3.addLayout(wb); self.win_msg = QLabel(""); self.win_msg.setWordWrap(True); v3.addWidget(self.win_msg)
        row2.addWidget(f3, 1)

        f4, v4 = glassui.section("📡 المايكروتك", None, "الدخول والبورتات والتحويل في «ربط جوال المدير» ← ① الاتصال")
        self.mt_chip = chip("—", "#4B5563", "#EEF0F3"); v4.addWidget(self.mt_chip)
        mb = QHBoxLayout(); mb.addWidget(icon_btn("⚙ إعدادات المايكروتك", lambda: self.win.open("mgrlink") if self.win else None, "settings", "", ""))
        mb.addWidget(icon_btn("🔄 مزامنة الحظر", self.mt_sync, "refresh", "", "")); mb.addStretch(); v4.addLayout(mb)
        self.mt_msg = QLabel(""); self.mt_msg.setWordWrap(True); v4.addWidget(self.mt_msg)
        row2.addWidget(f4, 1)

    # ------------------------------------------------------------ السجل والحظر
    def _logtab(self, bv):
        row = QHBoxLayout(); row.setSpacing(12); bv.addLayout(row)
        f, v = glassui.section("📝 سجل الحماية — يكتبه البرنامج بنفسه", None)
        fh = QHBoxLayout(); self.flt = QComboBox(); [self.flt.addItem(T(t), k) for k, t in FILTERS]; self.flt.currentIndexChanged.connect(self.fill_log)
        self.q = QLineEdit(); self.q.setPlaceholderText(T("🔎 بحث بالعنوان أو النص…")); self.q.textChanged.connect(self.fill_log)
        fh.addWidget(self.flt); fh.addWidget(self.q, 1); fh.addWidget(icon_btn("⬇ تصدير", self.export_log, "download", "", "")); v.addLayout(fh)
        self.log_t = make_tbl(["", "الوقت", "العنوان", "ماذا حدث", "المحاولات", "الإجراء والسبب", "بواسطة"], [3, 5]); self.log_t.setMinimumHeight(520)
        self.log_t.itemSelectionChanged.connect(self.show_detail); v.addWidget(self.log_t)
        row.addWidget(f, 5)
        side = QVBoxLayout(); side.setSpacing(12)
        f2, v2 = glassui.section("⛔ العناوين المحظورة الآن", None)
        self.ban_t = make_tbl(["العنوان", "السبب", "المتبقي", "المرة"], [1]); self.ban_t.setMinimumHeight(250); v2.addWidget(self.ban_t)
        b = QHBoxLayout(); b.addWidget(icon_btn("🔓 فك الحظر", self.unban, "lock", "", "", perm="automation")); b.addWidget(icon_btn("⛔ حظر عنوان يدوياً", self.manual_ban, "ban", "", "", perm="automation")); v2.addLayout(b)
        side.addWidget(f2)
        f3, v3 = glassui.section("🗂 تفاصيل الحدث المختار", None)
        f3.setStyleSheet(f3.styleSheet() + "QFrame#gsec{background:%s;border:1px solid #E3C77F}" % IVORY)
        self.det = QLabel(T("اختر حدثاً من السجل")); self.det.setWordWrap(True); self.det.setTextFormat(Qt.RichText); self.det.setTextInteractionFlags(Qt.TextSelectableByMouse); v3.addWidget(self.det)
        self.note = QLineEdit(); self.note.setPlaceholderText(T("📝 أضف ملاحظة على هذا الحدث…")); v3.addWidget(self.note)
        v3.addWidget(icon_btn("حفظ الملاحظة", self.save_note, "save", "", "", perm="automation"))
        side.addWidget(f3); side.addStretch()
        sw = QWidget(); sw.setLayout(side); row.addWidget(sw, 3)

    # ------------------------------------------------------------ جدار الأجهزة
    def _devtab(self, bv):
        row = QHBoxLayout(); row.setSpacing(12); bv.addLayout(row)
        f, v = glassui.section("📱 الأجهزة المرتبطة", None, "اضغط على جوال لفتح جداره")
        self.dev_t = make_tbl(["الموظف", "الجهاز", "الحالة"], [0]); self.dev_t.setMinimumHeight(560); self.dev_t.itemSelectionChanged.connect(self.load_dev); v.addWidget(self.dev_t)
        row.addWidget(f, 2)
        right = QVBoxLayout(); right.setSpacing(12)
        f1, v1 = glassui.section("🧱 جدار حماية الجهاز", None)
        f1.setStyleSheet(f1.styleSheet() + "QFrame#gsec{border:2px solid %s}" % GOLD)
        self.dev_head = QLabel(T("اختر جوالاً من القائمة")); self.dev_head.setTextFormat(Qt.RichText); self.dev_head.setWordWrap(True); v1.addWidget(self.dev_head)
        right.addWidget(f1)
        mid = QHBoxLayout(); mid.setSpacing(12)
        f2, v2 = glassui.section("🚪 ما يُفتح له — حسب عمله فقط", None, "الباقي مغلق تلقائياً")
        sg = QGridLayout(); self.svc = {}
        icons = {"errand": "🚶", "break": "☕", "leave": "🏖", "loan": "💵", "payslip": "💰", "month": "📅", "fix": "🛠", "swap": "🔄", "ask": "✉️", "offline": "📴", "team": "👥"}
        for i, (k, n) in enumerate(appctl.SERVICES):
            c = QCheckBox("%s  %s" % (icons.get(k, "•"), T(n))); sg.addWidget(c, i // 2, i % 2); self.svc[k] = c
        fp = QLabel("👆  " + T("بصمة دخول وخروج — مفتوحة دائماً")); fp.setStyleSheet("font-weight:800;color:#1F7A55"); v2.addWidget(fp); v2.addLayout(sg)
        tb = QHBoxLayout(); tb.addWidget(icon_btn("نفس صلاحيات الدور", lambda: self._svc_preset("role"), "list", "", "")); tb.addWidget(icon_btn("البصمة فقط (الأقل)", lambda: self._svc_preset("none"), "lock", "", "")); tb.addStretch(); v2.addLayout(tb)
        mid.addWidget(f2, 3)
        col = QVBoxLayout(); col.setSpacing(12)
        f3, v3 = glassui.section("🕒 متى يُفتح له — وقت دوامه", None)
        self.p_hours = QCheckBox(T("مفتوح وقت دوامه فقط (يتبع ورديته تلقائياً)")); v3.addWidget(self.p_hours)
        gh = QHBoxLayout(); gh.addWidget(QLabel(T("سماح قبل الدوام وبعده:"))); self.p_grace = QSpinBox(); self.p_grace.setRange(0, 240); self.p_grace.setSuffix(T(" دقيقة")); gh.addWidget(self.p_grace); gh.addStretch(); v3.addLayout(gh)
        self.p_shift = QLabel(""); self.p_shift.setObjectName("hint"); v3.addWidget(self.p_shift); col.addWidget(f3)
        f4, v4 = glassui.section("📄 مدة العقد", None)
        self.p_contract = QCheckBox(T("يُغلق تلقائياً عند انتهاء عقد الموظف")); v4.addWidget(self.p_contract)
        uh = QHBoxLayout(); uh.addWidget(QLabel(T("أو حتى تاريخ:"))); self.p_until = QLineEdit(); self.p_until.setPlaceholderText("2027-12-31"); self.p_until.setLayoutDirection(Qt.LeftToRight); uh.addWidget(self.p_until); v4.addLayout(uh)
        self.p_cinfo = QLabel(""); self.p_cinfo.setObjectName("hint"); v4.addWidget(self.p_cinfo); col.addWidget(f4)
        f5, v5 = glassui.section("🌐 من أين يُسمح له", None)
        self.p_lan = QCheckBox(T("📶 من داخل الشركة")); self.p_ext = QCheckBox(T("🌐 من خارج الشركة")); v5.addWidget(self.p_lan); v5.addWidget(self.p_ext); col.addWidget(f5)
        cw = QWidget(); cw.setLayout(col); mid.addWidget(cw, 2)
        right.addLayout(mid)
        low = QHBoxLayout(); low.setSpacing(12)
        f6, v6 = glassui.section("📝 سجل هذا الجهاز", None)
        self.dev_log = QListWidget(); self.dev_log.setMinimumHeight(150); self.dev_log.setStyleSheet("QListWidget{background:transparent;border:none}"); v6.addWidget(self.dev_log); low.addWidget(f6, 3)
        f7, v7 = glassui.section("⏻ إجراءات سريعة", None)
        ag = QGridLayout()
        ag.addWidget(icon_btn("⏸ إيقاف مؤقت / تشغيل", self.dev_pause, "pending", "", "", perm="automation"), 0, 0)
        ag.addWidget(icon_btn("🔗 كود ربط جديد", lambda: self.win.open("emplink") if self.win else None, "key", "", ""), 0, 1)
        ag.addWidget(icon_btn("✂ فصل الجهاز", self.dev_unlink, "trash", "", "", perm="automation"), 1, 0)
        bb = icon_btn("⛔ فصل وحظر", lambda: self.dev_unlink(ban=True), "ban", "", "", perm="automation"); bb.setStyleSheet("QPushButton{background:#C0362C;color:#fff;border-radius:12px;padding:8px;font-weight:800}"); ag.addWidget(bb, 1, 1)
        v7.addLayout(ag); v7.addWidget(icon_btn("✓ حفظ جدار هذا الجهاز", self.dev_save, "save", "", "", perm="automation", primary=True)); low.addWidget(f7, 2)
        right.addLayout(low)
        rw = QWidget(); rw.setLayout(right); row.addWidget(rw, 5)

    # ================================================================ البيانات
    def refresh(self):
        r = self.repo; c = self.shield().conf()
        self.s_max.setValue(c["max"]); self.s_win.setValue(c["window"] // 60); self.s_wl.setText(", ".join(c["whitelist"]))
        for t in (self.t_on, self.t_lan, self.t_win, self.t_note, self.t_vc, self.t_vcl, self.t_acc, self.t_one):
            t.setChecked(r.setting(t._key, "1") == "1")
        for t in (self.t_mt, self.t_idle):
            t.setChecked(r.setting(t._key, "0") == "1")
        self.s_mttl.setValue(max(1, int(r.num_setting("mgr_code_ttl", 180) or 180) // 60))
        set_chip(self.mt_chip, ("📶 " + r.setting("mt_host", "")) if r.setting("mt_host", "") else "غير مربوط", "ok" if r.setting("mt_host", "") else "gray")
        self.win_t.setRowCount(0) if not self.win_t.rowCount() else None
        if not self.win_t.rowCount():
            put_rows(self.win_t, [("🚪" if a == "allow" else "⛔", T(ar), port, "—", T(why)) for _, a, port, _, ar, why in SH.win_rules(int(r.num_setting("mobile_port", 8787)))])
        self.tick(); self.fill_log(); self.fill_devs()

    def tick(self):
        if not self.isVisible():
            return
        r = self.repo; sh = self.shield(); stt = sh.stats()
        on = r.setting("ext_on", "0") == "1"
        set_chip(self.ext_chip, "● مفعّل ويعمل من الخارج" if on else "○ داخل الشركة فقط", "ok" if on else "gray")
        lan = "%s:%d" % (__import__("zkdesk.mobile", fromlist=["x"]).lan_ip(), int(r.num_setting("mobile_port", 8787)))
        ext = r.setting("mobile_external", "") or "—"
        self.addr_l.setText("🌐 <b>%s</b> <span style='font-family:Consolas;font-size:16px'>%s</span> &nbsp;<span style='color:%s'>%s</span>&nbsp; 🖥 <b>%s</b> <span style='font-family:Consolas;font-size:16px'>%s</span>"
                            % (T("عنوان الجوالات"), ext, GOLD, arrow(), T("السيرفر"), lan))
        self.k_try.set(stt["attempts"]); self.k_ban.set(stt["banned"])
        self.k_port.set(len(SH.DANGEROUS) if r.setting("shield_win_applied", "") else 0)
        st = self.state(); self.k_dev.set(sum(1 for d in list(st.devices().values()) + list(st.emp_devices().values()) if d.get("active")))
        self.layer_l["phone"].setText("✓ " + T("موثوق")); self.layer_l["net"].setText("🔒 " + T("مشفّر"))
        self.layer_l["mt"].setText(("✓ " + T("متصل · يحظر")) if r.setting("shield_mt", "0") == "1" else T("غير مربوط (اختياري)"))
        self.layer_l["win"].setText(("✓ " + T("مطبّق") + " " + r.setting("shield_win_applied", "")[:16]) if r.setting("shield_win_applied", "") else T("غير مطبّق بعد"))
        self.layer_l["srv"].setText(("✓ " + T("يعمل")) if (self.srv() and self.srv().httpd) else T("متوقف على هذا الجهاز"))
        self.recent.clear()
        for x in sh.log_rows()[:7]:
            self.recent.addItem("%s  %s  %s — %s\n      %s" % (KIND_ICON.get(x["kind"], "•"), x["t"][11:16], x["action"] or x["what"], x["ip"] or x["by"], x["reason"]))

    # ------------------------------------------------------------ حفظ الإعدادات
    def save_settings(self):
        if not self.need("automation"):
            return
        r = self.repo
        r.set_setting("shield_max", self.s_max.value()); r.set_setting("shield_window_min", self.s_win.value())
        wl = [x.strip() for x in self.s_wl.text().replace("،", ",").split(",") if x.strip()]
        bad = [x for x in wl if not SH.in_nets(x.split("/")[0], ["0.0.0.0/0", "::/0"])]
        if bad:
            return say(self, "عنوان غير صالح: %s" % ", ".join(bad), True, "جدار الحماية")
        r.set_setting("shield_whitelist", json.dumps(wl))
        for t in (self.t_on, self.t_lan, self.t_win, self.t_mt, self.t_note, self.t_vc, self.t_vcl, self.t_acc, self.t_one, self.t_idle):
            r.set_setting(t._key, "1" if t.isChecked() else "0")
        r.set_setting("mgr_code_ttl", self.s_mttl.value() * 60)
        self.shield().log("config", "", "تعديل إعدادات جدار الحماية", "حُفظ", "الحظر بعد %d محاولات خلال %d دقيقة" % (self.s_max.value(), self.s_win.value()),
                          by=getattr(self.win, "user_name", "") or "المدير")
        self.log("تعديل إعدادات جدار الحماية"); say(self, "تم الحفظ.", False, "جدار الحماية"); self.refresh()

    # ------------------------------------------------------------ ويندوز
    def win_apply(self):
        if not self.need("automation"):
            return
        r = self.repo; sh = self.shield(); by = getattr(self.win, "user_name", "") or "المدير"
        self.win_msg.setText(T("⏳ جارِ التطبيق…"))
        run_bg(self, lambda: SH.win_apply(r, int(r.num_setting("mobile_port", 8787)), shield=sh, by=by),
               lambda res, err: (self.win_msg.setText(T("تعذّر: ") + str(err) if err else "<br>".join("%s %s %s" % ("✅" if ok else "❌", T(n), ("— " + m) if m else "") for n, ok, m in res)),
                                 self.win_check()))

    def win_check(self):
        r = self.repo
        run_bg(self, lambda: SH.win_status(int(r.num_setting("mobile_port", 8787))),
               lambda res, err: put_rows(self.win_t, [("🚪" if "مفتوح" == st else ("⛔" if "مغلق" in st else "⚪"), T(ar), port, T(st), T(why)) for ar, port, st, why in (res or [])]) if not err else None)

    def win_remove(self):
        if not self.need("automation") or not ask(self, "إزالة كل قواعد AUREX من جدار ويندوز؟"):
            return
        r = self.repo; sh = self.shield()
        run_bg(self, lambda: SH.win_remove(r, shield=sh), lambda *_: (self.win_msg.setText(T("أُزيلت قواعد AUREX.")), self.win_check()))

    # ------------------------------------------------------------ المايكروتك
    def mt_sync(self):
        r = self.repo; sh = self.shield()
        run_bg(self, lambda: SH.mt_sync(sh, SH.MikroTik.from_repo(r)),
               lambda n, err: (self.mt_msg.setText("❌ " + str(err) if err else T("🔄 تمت المزامنة — %d عنوان جديد من المايكروتك") % n), self.fill_log()))

    # ------------------------------------------------------------ السجل
    def _rows(self):
        k = self.flt.currentData(); q = self.q.text().strip().lower(); rows = self.shield().log_rows()
        def ok(x):
            if k == "ban" and not (str(x["action"]).startswith("حُظر") or x["kind"] in ("unban", "expire")):
                return False
            if k == "try" and x["kind"] not in SH.KINDS:
                return False
            if k == "port" and x["kind"] != "port":
                return False
            if k == "link" and x["kind"] not in ("link", "access", "config"):
                return False
            if k == "policy" and x["kind"] != "policy":
                return False
            return not q or q in json.dumps(x, ensure_ascii=False).lower()
        return [(i, x) for i, x in enumerate(rows) if ok(x)]

    def fill_log(self):
        rows = self._rows()[:400]
        put_rows(self.log_t, [(KIND_ICON.get(x["kind"], "•"), x["t"][5:16], x["ip"] or "—", x["what"], x["n"] or "—", "%s\n%s" % (x["action"], x["reason"] + (("  📝 " + x["note"]) if x.get("note") else "")), x["by"])
                              for _, x in rows], [i for i, _ in rows])
        bans = self.shield().active_bans()
        put_rows(self.ban_t, [(b["ip"], b.get("reason", ""), b["left"], b.get("times", 1)) for b in bans], [b["ip"] for b in bans])

    def show_detail(self):
        i = sel_data(self.log_t)
        if i is None:
            return
        rows = self.shield().log_rows()
        if not (0 <= i < len(rows)):
            return
        x = rows[i]; self._sel = i
        where = " ".join("<span style='background:#E3F4EC;color:#1F7A55;border-radius:8px;padding:2px 6px'>%s</span>" % w for w in x.get("where") or []) or "—"
        self.det.setText("<table cellpadding=3>" + "".join("<tr><td><b>%s</b></td><td>%s</td></tr>" % (T(a), b) for a, b in (
            ("🌐 العنوان", "<span style='font-family:Consolas'>%s</span>" % (x["ip"] or "—")), ("⚠️ النوع", "%s %s" % (KIND_ICON.get(x["kind"], ""), x["what"])),
            ("🕒 الوقت", x["t"]), ("🔢 المحاولات", x["n"] or "—"), ("⛔ الإجراء", x["action"]), ("📌 السبب", x["reason"]), ("🧱 أين طُبّق", where), ("👤 بواسطة", x["by"]))) + "</table>")
        self.note.setText(x.get("note", ""))

    def save_note(self):
        if getattr(self, "_sel", None) is None:
            return
        self.shield().add_note(self._sel, self.note.text()); self.fill_log()

    def unban(self):
        ip = sel_data(self.ban_t)
        if not ip:
            return say(self, "اختر عنواناً من قائمة المحظورين.", False)
        note, ok = QInputDialog.getText(self, T("فك الحظر"), T("سبب فك الحظر (يُكتب في السجل):"))
        if ok:
            self.shield().unban(ip, by=getattr(self.win, "user_name", "") or "المدير", note=note); self.fill_log()

    def manual_ban(self):
        ip, ok = QInputDialog.getText(self, T("حظر عنوان"), T("عنوان IP:"))
        if not ok or not ip.strip():
            return
        why, ok = QInputDialog.getText(self, T("حظر عنوان"), T("السبب:"))
        try:
            self.shield().ban(ip.strip(), "manual", why or "حظر يدوي", by=getattr(self.win, "user_name", "") or "المدير")
        except ValueError as e:
            return say(self, str(e), True)
        self.fill_log()

    def export_log(self):
        fn, _ = QFileDialog.getSaveFileName(self, T("تصدير السجل"), "AUREX_Shield_Log_%s.csv" % datetime.now().strftime("%Y%m%d"), "CSV (*.csv)")
        if not fn:
            return
        with open(fn, "w", newline="", encoding="utf-8-sig") as fp:
            w = csv.writer(fp); w.writerow(["الوقت", "النوع", "العنوان", "ماذا حدث", "المحاولات", "الإجراء", "السبب", "بواسطة", "أين", "ملاحظة"])
            for _, x in self._rows():
                w.writerow([x["t"], x["kind"], x["ip"], x["what"], x["n"], x["action"], x["reason"], x["by"], " + ".join(x.get("where") or []), x.get("note", "")])
        say(self, "تم التصدير.", False)

    # ------------------------------------------------------------ جدار الأجهزة
    def fill_devs(self):
        from .. import mobile
        devs = self.state().emp_devices(); rows, ids = [], []
        for did, d in devs.items():
            if not d.get("active"):
                continue
            e = self.repo.employee(d.get("emp_id"))
            st = "⏸ متوقف" if d.get("paused") else ("🔴 انتهى العقد" if "انتهت" in mobile.device_policy_block(self.repo, {**d, "paused": False, "pol": {**mobile.device_pol(d), "hours": False, "lan": True, "ext": True}}, "127.0.0.1") else "🟢 مفعّل")
            rows.append(("%s — %s" % (e["code"] if e else "؟", d["name"]), d.get("dev") or "—", st)); ids.append(did)
        cur = sel_data(self.dev_t); put_rows(self.dev_t, rows, ids)
        if cur in ids:
            self.dev_t.selectRow(ids.index(cur))

    def load_dev(self):
        from .. import mobile
        did = sel_data(self.dev_t)
        if not did:
            return
        d = self.state().emp_devices().get(did) or {}; pol = mobile.device_pol(d); e = self.repo.employee(d.get("emp_id"))
        allowed = appctl.allowed(self.repo, d.get("emp_id")) if e else set()
        self.dev_head.setText("<span style='font-size:17px'><b>%s %s</b></span><br><span style='color:#5F6577'>%s · %s · %s %s · %s %s</span>" % (
            T("جدار حماية: جوال"), d.get("name", ""), d.get("dev", "") or "—", (e or {}).get("code", ""), T("مربوط منذ"), d.get("created", ""), T("بـ"), d.get("how", "QR")))
        for k, c in self.svc.items():
            c.setChecked(k in allowed)
        self.p_hours.setChecked(bool(pol["hours"])); self.p_grace.setValue(int(pol.get("grace") or 0)); self.p_contract.setChecked(bool(pol.get("contract", True)))
        self.p_until.setText(pol.get("until") or ""); self.p_lan.setChecked(bool(pol["lan"])); self.p_ext.setChecked(bool(pol["ext"]))
        sh = mobile.emp_shift(self.repo, e) if e else {}
        self.p_shift.setText(T("وردية اليوم: %s – %s") % (sh.get("shift_start") or "—", sh.get("shift_end") or "—"))
        self.p_cinfo.setText(T("نهاية عقد الموظف: %s") % ((e or {}).get("contract_end") or T("غير محدد")))
        self.dev_log.clear()
        for x in self.shield().log_rows():
            if d.get("name") and d["name"] in (x["what"] + x["reason"]) or (d.get("ip") and x["ip"] == d.get("ip") and x["kind"] in ("policy", "link")):
                self.dev_log.addItem("%s %s  %s — %s" % (KIND_ICON.get(x["kind"], "•"), x["t"][5:16], x["action"], x["reason"]))
                if self.dev_log.count() >= 30:
                    break

    def _svc_preset(self, kind):
        did = sel_data(self.dev_t); d = self.state().emp_devices().get(did) or {}
        if not d:
            return
        base = set(appctl.roles(self.repo)[appctl.emp_role(self.repo, d.get("emp_id"))]) if kind == "role" else set()
        for k, c in self.svc.items():
            c.setChecked(k in base)

    def dev_save(self):
        from .. import mobile
        did = sel_data(self.dev_t); st = self.state(); d = st.emp_devices().get(did) or {}
        if not d:
            return say(self, "اختر جوالاً أولاً.", False)
        until = self.p_until.text().strip()
        if until:
            try:
                datetime.strptime(until, "%Y-%m-%d")
            except ValueError:
                return say(self, "التاريخ بصيغة 2027-12-31", True)
        mobile.set_device_pol(st, did, {"hours": self.p_hours.isChecked(), "grace": self.p_grace.value(), "contract": self.p_contract.isChecked(), "until": until,
                                        "lan": self.p_lan.isChecked(), "ext": self.p_ext.isChecked()})
        eid = d.get("emp_id"); role = appctl.emp_role(self.repo, eid); base = set(appctl.roles(self.repo)[role])
        want = {k for k, c in self.svc.items() if c.isChecked()}
        appctl.set_employee(self.repo, eid, role, add=sorted(want - base), remove=sorted(base - want))
        self.shield().log("policy", "", "تعديل جدار جوال %s" % d.get("name", ""), "حُفظ", "مفتوح له %d خدمة · %s" % (len(want), "وقت الدوام فقط" if self.p_hours.isChecked() else "كل الوقت"),
                          by=getattr(self.win, "user_name", "") or "المدير")
        self.log("تعديل جدار جوال: %s" % d.get("name", "")); say(self, "تم حفظ جدار هذا الجهاز.", False); self.fill_devs()

    def dev_pause(self):
        from .. import mobile
        did = sel_data(self.dev_t); st = self.state(); d = st.emp_devices().get(did) or {}
        if d:
            mobile.set_device_pol(st, did, paused=not d.get("paused"))
            self.shield().log("policy", "", "%s جوال %s" % ("إيقاف مؤقت" if not d.get("paused") else "إعادة تشغيل", d["name"]), "حُفظ", "بقرار المدير", by=getattr(self.win, "user_name", "") or "المدير")
            self.fill_devs()

    def dev_unlink(self, ban=False):
        did = sel_data(self.dev_t); st = self.state(); d = st.emp_devices().get(did) or {}
        if not d or not ask(self, ("فصل جوال %s وحظر آخر عنوان له؟" if ban else "فصل جوال %s؟") % d["name"]):
            return
        st.revoke_emp(did)
        if ban and d.get("ip") and not SH.in_nets(d["ip"], SH.SAFE_NETS):
            st.shield.ban(d["ip"], "manual", "فصل وحظر جوال %s" % d["name"], by=getattr(self.win, "user_name", "") or "المدير")
        st.shield.log("link", d.get("ip", ""), "فصل جوال %s" % d["name"], "فُصل" + (" وحُظر" if ban else ""), "بقرار المدير", by=getattr(self.win, "user_name", "") or "المدير")
        self.fill_devs()


# ================================================================== ربط جوال الموظف
class EmpLinkPage(_Base):
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "ربط جوال الموظف", "تطبيق الحضور — رمز QR + كود تحقق من 8 أحرف")
        self.win = win; self._head.hide(); self.v.setSpacing(10); self.token = None; self.exp = 0; self.eid = None; self.known = set()
        self.v.addWidget(glassui.banner("📱 ربط جوال الموظف", "شاشة كاملة لكل الموظفين: من مربوط ومن لا — الربط بالرمز + كود 8 أحرف، وما يُفتح لكل جوال", "phone"))
        kr = QHBoxLayout()
        self.k_on = glassui.Stat("phone", "جوال مربوط", "#1F7A55"); self.k_no = glassui.Stat("emp", "موظف بدون جوال", "#4B5563")
        self.k_pause = glassui.Stat("pending", "متوقف مؤقتاً", "#2F5FA8"); self.k_rej = glassui.Stat("ban", "محاولة ربط مرفوضة اليوم", "#C0362C")
        for w in (self.k_on, self.k_no, self.k_pause, self.k_rej):
            kr.addWidget(w, 1)
        self.v.addLayout(kr)
        body = QHBoxLayout(); body.setSpacing(12)
        # ---- قائمة الموظفين
        f, v = glassui.section("👥 الموظفون", None)
        # 100.37.1: البحث يفلتر قائمة الموظفين المحمّلة بالذاكرة بعد توقّف قصير بالكتابة (كان يحمّل ويفك تشفير كل الموظفين
        # ويقرأ سجل الجدار مع كل حرف)
        self._emps = None
        self._deb = QTimer(self); self._deb.setSingleShot(True); self._deb.setInterval(200); self._deb.timeout.connect(self.fill)
        self.q = QLineEdit(); self.q.setPlaceholderText(T("🔎 ابحث بالاسم أو الرقم…")); self.q.textChanged.connect(self._deb.start); v.addWidget(self.q)
        self.flt = QComboBox(); [self.flt.addItem(T(t), k) for k, t in (("all", "الكل"), ("on", "مربوط"), ("no", "بدون جوال"), ("pause", "متوقف"))]; self.flt.currentIndexChanged.connect(self.fill); v.addWidget(self.flt)
        self.lst = QListWidget(); self.lst.setMinimumWidth(300); self.lst.currentItemChanged.connect(self.pick)
        self.lst.setStyleSheet("QListWidget{background:transparent;border:none}QListWidget::item{background:#fff;border:1px solid #E5DFD0;border-radius:12px;padding:8px;margin:3px}"
                               "QListWidget::item:selected{background:%s;border:2px solid %s;color:%s}" % (IVORY, GOLD, NAVY))
        v.addWidget(self.lst, 1); body.addWidget(f, 3)
        # ---- الربط
        c, cv = glassui.section("🔗 ربط الجوال", None)
        c.setStyleSheet(c.styleSheet() + "QFrame#gsec{border:2px solid %s}" % GOLD)
        hh = QHBoxLayout(); self.who = QLabel(T("اختر موظفاً من القائمة")); self.who.setTextFormat(Qt.RichText); self.who.setWordWrap(True); hh.addWidget(self.who, 1)
        self.timer_chip = chip("—", "#7D5C0E", "#FBF1D6"); hh.addWidget(self.timer_chip); cv.addLayout(hh)
        self.steps = stepper([("اختيار الموظف", "من القائمة"), ("ما يُفتح له", "الخدمات ووقت الدوام"), ("الرمز + الكود", "على جواله الآن"), ("مربوط", "يظهر هنا تلقائياً")]); cv.addWidget(self.steps)
        self.lan_l = QLabel(""); self.lan_l.setTextFormat(Qt.RichText); self.lan_l.setWordWrap(True)
        self.lan_l.setStyleSheet("background:#F2FAF6;border:1px solid #CDEBDC;border-radius:12px;padding:6px 10px;color:#1F5F45;font-weight:700"); cv.addWidget(self.lan_l)
        gb = QHBoxLayout(); gb.addWidget(icon_btn("🔳 إنشاء الرمز والكود", self.make, "key", "", "", perm="automation", primary=True))
        gb.addWidget(icon_btn("🔄 كود جديد", self.make, "refresh", "", "", perm="automation")); self.hide_b = icon_btn("👁 إخفاء الكود", lambda: self.code.toggle(), "lock", "", ""); gb.addWidget(self.hide_b)
        gb.addWidget(icon_btn("🖨 حفظ الرمز فقط (صورة)", self.save_qr, "print", "", "")); gb.addStretch(); cv.addLayout(gb)
        qrw = QHBoxLayout(); qrw.setSpacing(18)
        qcol = QVBoxLayout(); ql = chip("① امسح بتطبيق الموظف", "#2F5FA8", "#E4EEFB"); qcol.addWidget(ql, 0, Qt.AlignCenter)
        self.qr = QLabel(); self.qr.setFixedSize(220, 220); self.qr.setAlignment(Qt.AlignCenter); self.qr.setStyleSheet("background:#fff;border:2px solid %s;border-radius:18px" % GOLD2); qcol.addWidget(self.qr)
        qrw.addLayout(qcol)
        ccol = QVBoxLayout(); ccol.addWidget(chip("② كود التحقق (8 أحرف) — أعطه للموظف شفهياً", "#7D5C0E", "#FBF1D6"), 0, Qt.AlignCenter)
        self.code = CodeBox(); ccol.addWidget(self.code)
        for ic, t in (("🗣", "أعطِ الكود للموظف شفهياً أو بالهاتف — لا تصوّره مع الرمز"), ("1️⃣", "يُستخدم مرة واحدة لهذا الموظف فقط"),
                      ("⛔", "3 أخطاء = يُلغى الكود ويُحظر العنوان ويُسجَّل السبب"), ("⏱", "صالح 10 دقائق فقط ثم ينتهي تلقائياً")):
            w, _ = row_item(ic, t); ccol.addWidget(w)
        qrw.addLayout(ccol, 1); cv.addLayout(qrw)
        low = QHBoxLayout(); low.setSpacing(10)
        s1, sv = glassui.section("🚪 ما سيُفتح له", None)
        self.svc_l = QLabel(""); self.svc_l.setWordWrap(True); self.svc_l.setTextFormat(Qt.RichText); sv.addWidget(self.svc_l)
        sv.addWidget(icon_btn("تعديل (جدار الجهاز)", lambda: self.win.open("shield") if self.win else None, "edit", "", "")); low.addWidget(s1, 1)
        s2, s2v = glassui.section("🔔 حالة الطلب", None)
        s2.setStyleSheet(s2.styleSheet() + "QFrame#gsec{background:%s;border:1px solid #E3C77F}" % IVORY)
        self.state_l = QLabel(T("أنشئ الرمز والكود لهذا الموظف")); self.state_l.setWordWrap(True); self.state_l.setTextFormat(Qt.RichText); s2v.addWidget(self.state_l)
        s2v.addWidget(icon_btn("✖ إلغاء الطلب", self.cancel, "ban", "", "", perm="automation")); low.addWidget(s2, 1)
        cv.addLayout(low)
        self.mydevs = make_tbl(["جوالات هذا الموظف", "الجهاز", "آخر ظهور", "الحالة"], [0, 1]); self.mydevs.setMaximumHeight(130); cv.addWidget(self.mydevs)
        db = QHBoxLayout(); db.addWidget(icon_btn("✂ فصل الجوال المحدد", self.unlink, "trash", "", "", perm="automation")); db.addStretch(); cv.addLayout(db)
        body.addWidget(c, 7)
        # ---- يسار
        side = QVBoxLayout(); side.setSpacing(12)
        a, av = glassui.section("📲 تطبيق الموظف", None)
        for ic, t in (("🔳", "① يمسح الرمز"), ("🔑", "② يكتب كود الـ8 أحرف"), ("✅", "③ يُربط فوراً بعد الكود الصحيح"), ("🔒", "④ يضع رمز قفل للتطبيق")):
            w, _ = row_item(ic, t); av.addWidget(w)
        side.addWidget(a)
        b, bv2 = glassui.section("📋 قوالب الصلاحيات", None)
        for k, ic, t, sub in (("none", "👆", "البصمة فقط", "الأقل"), ("employee", "👤", "موظف عادي", "حسب دور الموظف"), ("supervisor", "⭐", "مشرف قسم", "+ فريقي"), ("admin", "🏢", "إداري", "كل الخدمات")):
            btn = QPushButton("%s  %s  —  %s" % (ic, T(t), T(sub))); btn.setStyleSheet("text-align:right;padding:8px;border:1px solid #E5DFD0;border-radius:10px;background:#fff;font-weight:700")
            btn.clicked.connect(lambda _=False, kk=k: self.template(kk)); bv2.addWidget(btn)
        side.addWidget(b)
        p, pv = glassui.section("🛡 حماية الربط", None)
        self.t_vc = toggle("🔑 كود 8 أحرف إلزامي", "pair_vcode", repo); self.t_one = toggle("📱 جوال واحد لكل موظف", "emp_one_phone", repo); self.t_ban = toggle("⛔ 3 أخطاء = حظر", "shield_on", repo)
        for t in (self.t_vc, self.t_one, self.t_ban):
            t.toggled.connect(lambda val, tt=t: self.repo.set_setting(tt._key, "1" if val else "0")); pv.addWidget(t)
        side.addWidget(p); side.addStretch()
        sw = QWidget(); sw.setLayout(side); body.addWidget(sw, 3)
        self._tabs(("🔗  ① ربط الجوال", "🌐  ② الشبكة والموقع GPS"), (body, self._netgps))
        self.tm = theme.vis_timer(self, 1000, self.tick)      # 100.37.1: العدّاد والصفحة ظاهرة بس (فتح الصفحة ينادي refresh)

    def refresh(self):
        from .. import mobile
        self.lan_l.setText("📶 " + (T("الربط من داخل الشركة فقط — الرمز يحمل العنوان الداخلي %s") % mobile.lan_ip() if netlink.emp_lan_only(self.repo)
                                    else T("الربط من داخل الشركة ومن خارجها (اختيار المدير)")))
        self._emps = None; self.fill(); self.tick(); self._netgps_refresh()

    def _emp_list(self):
        """100.37.1: الموظفون يُحمَّلون مرة عند فتح/تحديث الصفحة، والبحث والفلتر من الذاكرة."""
        if self._emps is None:
            self._emps = self.repo.employees()
        return self._emps

    def _status(self):
        devs = self.state().emp_devices(); by = {}
        for did, d in devs.items():
            if d.get("active"):
                by.setdefault(d.get("emp_id"), []).append((did, d))
        return by

    def fill(self):
        self._deb.stop()
        by = self._status(); k = self.flt.currentData(); q = self.q.text().strip().lower()
        cur = self.eid; self.lst.blockSignals(True); self.lst.clear(); on = no = pause = 0
        for e in self._emp_list():
            ds = by.get(e["id"], []); paused = any(d.get("paused") for _, d in ds)
            st = "⏸ متوقف" if paused else ("🟢 مربوط" if ds else "⚪ بدون جوال")
            on += bool(ds) and not paused; no += not ds; pause += paused
            if k == "on" and not ds or k == "no" and ds or k == "pause" and not paused:
                continue
            if q and q not in ("%s %s" % (e["code"], e["name_ar"])).lower():
                continue
            dev = ds[0][1].get("dev") if ds else "—"
            it = QListWidgetItem("%s   %s\n%s · %s        %s" % ("📱" if ds else "▫", e["name_ar"], e["code"], dev or "—", T(st))); it.setData(Qt.UserRole, e["id"]); self.lst.addItem(it)
            if e["id"] == cur:
                self.lst.setCurrentItem(it)
        self.lst.blockSignals(False)
        self.k_on.set(on); self.k_no.set(no); self.k_pause.set(pause)
        today = datetime.now().strftime("%Y-%m-%d")
        self.k_rej.set(sum(1 for x in self.shield().log_rows() if x["t"].startswith(today) and x["kind"] in ("qr", "vcode", "pin", "app")))

    def pick(self, it, _prev=None):
        if not it:
            return
        self.eid = it.data(Qt.UserRole); e = self.repo.employee(self.eid)
        from .. import mobile
        sh = mobile.emp_shift(self.repo, e)
        self.who.setText("<span style='font-size:17px'><b>%s %s</b></span><br><span style='color:#5F6577'>%s %s · %s %s – %s · %s %s</span>" % (
            T("ربط جوال:"), e["name_ar"], T("رقم"), e["code"], T("وردية"), sh.get("shift_start") or "—", sh.get("shift_end") or "—", T("العقد حتى"), e.get("contract_end") or "—"))
        al = appctl.ordered(appctl.allowed(self.repo, self.eid))
        self.svc_l.setText("👆 %s &nbsp; " % T("البصمة") + " ".join("<span style='background:#E3F4EC;color:#1F7A55;border-radius:8px;padding:2px 6px'>✓ %s</span>" % T(appctl.SVC_AR[s]) for s in al))
        if self.token and self.token_eid != self.eid:
            self.token = None; self.code.set(""); self.qr.clear()
        self.steps.set(3 if self.token else 2); self.fill_mine()

    def fill_mine(self):
        ds = self._status().get(self.eid, [])
        put_rows(self.mydevs, [(d["name"], d.get("dev") or "—", seen_rtt(d), "⏸ متوقف" if d.get("paused") else "🟢") for did, d in ds], [did for did, _ in ds])

    def _mode(self):
        return "lan" if netlink.emp_lan_only(self.repo) else "auto"

    def make(self):
        if not self.need("automation"):
            return
        s = self.ready()
        if not s:
            return
        if self.eid is None:
            return say(self, "اختر موظفاً أولاً.", True, "ربط جوال الموظف")
        mode = self._mode()
        try:
            s.qr_payload_emp("x", mode)
        except ValueError as ex:
            return say(self, str(ex), True, "ربط جوال الموظف")
        self.token, v = s.state.emp_qr_new(self.eid); self.token_eid = self.eid; self.exp = s.state.now() + 600
        self.known = {did for did, _ in self._status().get(self.eid, [])}
        payload = s.qr_payload_emp(self.token, mode); self.payload = payload
        pm = qr_pixmap(payload, 210)
        if pm:
            self.qr.setPixmap(pm.scaled(208, 208, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.code.set(v if s.state.emp_qr[self.token].get("v") and self.repo.setting("pair_vcode", "1") == "1" else "")
        self.steps.set(3); self.state_l.setText("🔳 %s<br>🔑 %s" % (T("الرمز جاهز — بانتظار مسح الموظف"), T("بانتظار إدخال الكود…")))
        e = self.repo.employee(self.eid)
        self.shield().log("link", "", "إنشاء رمز + كود ربط لجوال %s" % e["name_ar"], "أُنشئ", "صالح 10 دقائق لمرة واحدة (%s)" % {"auto": "داخلي ثم خارجي", "lan": "داخل الشركة فقط"}[mode],
                          by=getattr(self.win, "user_name", "") or "المدير")
        self.log("إنشاء رمز وكود ربط جوال للموظف: %s" % e["name_ar"])

    def tick(self):
        if not self.token:
            set_chip(self.timer_chip, "—", "gray"); return
        s = self.srv(); left = int(self.exp - (s.state.now() if s else 0))
        if not s or self.token not in s.state.emp_qr or left <= 0:
            ds = self._status().get(self.token_eid, []); new = [d for did, d in ds if did not in self.known]
            if new:
                self.steps.set(5); set_chip(self.timer_chip, "✓ مربوط", "ok")
                self.state_l.setText("✅ <b>%s</b><br>%s · %s" % (T("رُبط الجوال بنجاح"), new[0].get("dev", ""), new[0].get("ip", "")))
            else:
                set_chip(self.timer_chip, "انتهى", "bad"); self.state_l.setText("⌛ " + T("انتهى الرمز أو أُلغي — أنشئ رمزاً جديداً"))
            self.token = None; self.code.set(""); self.qr.clear(); self.fill(); self.fill_mine(); return
        bad = s.state.emp_qr[self.token].get("bad", 0)
        set_chip(self.timer_chip, "⏱ الكود ينتهي بعد %02d:%02d" % (left // 60, left % 60), "warn")
        if bad:
            self.state_l.setText("🔳 %s<br>⚠️ <b style='color:#C0362C'>%s</b>" % (T("مسح الرمز"), T("كود خاطئ %d من 3") % bad))

    def cancel(self):
        s = self.srv()
        if s and self.token:
            s.state.emp_qr.pop(self.token, None)
        self.token = None; self.code.set(""); self.qr.clear(); self.state_l.setText(T("أُلغي الطلب.")); self.steps.set(2)

    def save_qr(self):
        if not self.token or self.qr.pixmap() is None or self.qr.pixmap().isNull():
            return say(self, "أنشئ الرمز أولاً.", False)
        fn, _ = QFileDialog.getSaveFileName(self, T("حفظ الرمز"), "AUREX_QR.png", "PNG (*.png)")
        if fn:
            self.qr.pixmap().save(fn)

    def template(self, kind):
        if self.eid is None or not self.need("automation"):
            return
        if kind == "none":
            role = appctl.emp_role(self.repo, self.eid); appctl.set_employee(self.repo, self.eid, role, remove=list(appctl.SVC))
        else:
            appctl.set_employee(self.repo, self.eid, kind)
        self.pick(self.lst.currentItem()); self.log("قالب صلاحيات (%s) للموظف %s" % (kind, self.eid))

    def unlink(self):
        did = sel_data(self.mydevs); st = self.state()
        if did and ask(self, "فصل هذا الجوال؟"):
            d = st.emp_devices().get(did, {}); st.revoke_emp(did)
            st.shield.log("link", d.get("ip", ""), "فصل جوال %s" % d.get("name", ""), "فُصل", "بقرار المدير", by=getattr(self.win, "user_name", "") or "المدير")
            self.fill(); self.fill_mine()


    # ================================================================ ② الشبكة والموقع GPS (100.25.0)
    def _netgps(self, bv):
        r = self.repo
        row = QHBoxLayout(); row.setSpacing(12); bv.addLayout(row)
        f, v = glassui.section("📶 الشبكة المسموحة", None, "الربط والبصمة من شبكة الشركة فقط — إلا الأجهزة المستثناة")
        f.setStyleSheet(f.styleSheet() + "QFrame#gsec{border:2px solid #1F7A55}")
        mh = QHBoxLayout(); self.net_lan = QRadioButton(T("📶 تطبيق الموظف يعمل فقط من داخل شبكة الشركة (الافتراضي)")); self.net_all = QRadioButton(T("🌐 داخل + خارج لكل الموظفين (غير موصى به)"))
        for rb in (self.net_lan, self.net_all):
            rb.setStyleSheet("font-weight:800"); mh.addWidget(rb)
        mh.addStretch(); v.addLayout(mh)
        self.net_info = QLabel(""); self.net_info.setTextFormat(Qt.RichText); self.net_info.setWordWrap(True); v.addWidget(self.net_info)
        w, _ = row_item("⛔", "محاولة ربط أو بصمة من خارج الشبكة ← رفض + تسجيل في جدار الحماية"); v.addWidget(w)
        # 100.30.2: ملاحظة + شبكات إضافية للشركة (فروع/VLAN بعناوين غير مألوفة)
        note = QLabel(T("ℹ️ جوالات المدير لا تتأثر بهذا الخيار. كل محاولة من خارج الشبكة تُرفض قبل أي تحقق وتُسجَّل في سجل جدار الحماية (مرة كل 10 دقائق لكل عنوان) — بلا حظر تلقائي، فالموظف في بيته ليس مهاجماً. شبكة مزوّد الإنترنت 100.64.x.x لا تُعدّ شبكة الشركة."))
        note.setObjectName("hint"); note.setWordWrap(True); v.addWidget(note)
        nx = QHBoxLayout(); nx.addWidget(QLabel(T("🧩 شبكات إضافية للشركة (اختياري):")))
        self.net_extra = QLineEdit(); self.net_extra.setLayoutDirection(Qt.LeftToRight); self.net_extra.setPlaceholderText("10.20.0.0/16, 172.31.5.0/24")
        nx.addWidget(self.net_extra, 1); v.addLayout(nx)
        v.addWidget(QLabel("<b>%s</b>" % T("🌐 استثناء: أجهزة مسموح لها من الخارج")))
        self.xt = make_tbl(["الموظف", "الجهاز", "مسموح حتى"], [0, 1]); self.xt.setMinimumHeight(200); v.addWidget(self.xt)
        xb = QHBoxLayout(); xb.addWidget(icon_btn("+ إضافة جهاز للاستثناء", self.add_exc, "new", "", "", perm="automation"))
        xb.addWidget(icon_btn("إلغاء الاستثناء", self.del_exc, "trash", "", "", perm="automation")); xb.addStretch(); v.addLayout(xb)
        sv = QHBoxLayout(); sv.addWidget(icon_btn("✓ حفظ الشبكة", self.save_net, "save", "", "", perm="automation", primary=True)); sv.addStretch(); v.addLayout(sv)
        row.addWidget(f, 1)

        g, gv = glassui.section("📍 الموقع GPS في تطبيق الموظفين", None, "بقرار مدير النظام — الموقع يؤخذ لحظة البصمة فقط، بلا تتبع")
        g.setStyleSheet(g.styleSheet() + "QFrame#gsec{border:2px solid %s}" % GOLD)
        gh = QHBoxLayout(); self.gps = {}
        for k, t in (("off", "⛔ معطّل"), ("warn", "📍 تسجيل فقط (يُحفظ مع البصمة)"), ("block", "🎯 إلزامي ضمن النطاق")):
            rb = QRadioButton(T(t)); rb.setStyleSheet("font-weight:800"); gh.addWidget(rb); self.gps[k] = rb
        gh.addStretch(); gv.addLayout(gh)
        gg = QGridLayout(); gg.setHorizontalSpacing(8)
        self.g_lat = QLineEdit(); self.g_lon = QLineEdit(); self.g_rad = QSpinBox(); self.g_rad.setRange(20, 20000); self.g_rad.setSuffix(T(" م")); self.g_rad.setSingleStep(10)
        for w_ in (self.g_lat, self.g_lon):
            w_.setLayoutDirection(Qt.LeftToRight); w_.setPlaceholderText("31.50412")
        gg.addWidget(QLabel(T("📍 خط العرض")), 0, 0); gg.addWidget(self.g_lat, 0, 1); gg.addWidget(QLabel(T("📍 خط الطول")), 0, 2); gg.addWidget(self.g_lon, 0, 3)
        gg.addWidget(QLabel(T("⭕ نصف القطر")), 1, 0); gg.addWidget(self.g_rad, 1, 1)
        gg.addWidget(icon_btn("📋 لصق من خرائط جوجل", self.paste_geo, "list", "", ""), 1, 2, 1, 2); gv.addLayout(gg)
        hint = QLabel(T("من خرائط جوجل: اضغط مطوّلاً على مكان الشركة ← انسخ الإحداثيات ← «لصق». للفروع المستقلة نطاق خاص من «الفروع المستقلة»."))
        hint.setObjectName("hint"); hint.setWordWrap(True); gv.addWidget(hint)
        eh = QHBoxLayout(); self.ex_l = QLabel(""); eh.addWidget(QLabel(T("👥 موظفون مستثنون من الـ GPS:"))); eh.addWidget(self.ex_l, 1)
        eh.addWidget(icon_btn("اختيار", self.pick_exempt, "emp", "", "", perm="automation")); gv.addLayout(eh)
        self.t_fake = toggle("⚠️ رفض الموقع الوهمي (Fake GPS)", "geo_nofake", r); gv.addWidget(self.t_fake)
        fx = QLabel("👁 " + T("الموقع وقت البصمة فقط — بلا تتبع مستمر (ثابت)")); fx.setStyleSheet("color:#1F7A55;font-weight:700"); gv.addWidget(fx)
        sg = QHBoxLayout(); sg.addWidget(icon_btn("✓ حفظ إعدادات الموقع", self.save_gps, "save", "", "", perm="automation", primary=True)); sg.addStretch(); gv.addLayout(sg)
        row.addWidget(g, 1)

    def _netgps_refresh(self):
        r = self.repo
        from .. import mobile
        (self.net_lan if netlink.emp_lan_only(r) else self.net_all).setChecked(True)
        self.net_extra.setText(", ".join(str(n) for n in mobile.parse_lan_nets(r.setting("emp_lan_nets", ""))[0]))
        self.net_info.setText("📶 %s <span style='font-family:Consolas'>%s</span> · %s" % (T("شبكة الشركة:"), ".".join(mobile.lan_ip().split(".")[:3]) + ".0/24", T("اكتُشفت تلقائياً")))
        ex = netlink.ext_exceptions(self.state())
        put_rows(self.xt, [(d.get("name", ""), d.get("dev") or "—", ((d.get("pol") or {}).get("xuntil") or T("دائم"))) for _, d in ex], [did for did, _ in ex])
        self.gps.get(r.setting("geo_mode", "off") or "off", self.gps["off"]).setChecked(True)
        self.g_lat.setText(r.setting("geo_lat", "")); self.g_lon.setText(r.setting("geo_lon", "")); self.g_rad.setValue(int(float(r.setting("geo_radius", "150") or 150)))
        self.t_fake.setChecked(r.setting("geo_nofake", "1") == "1")
        ex_ids = set(netlink.gps_exempt(r))                     # 100.37.1: مرة وحدة (كانت تُقرأ لكل موظف) ومن قائمة الصفحة المحمّلة
        names = [e["name_ar"] for e in self._emp_list() if e["id"] in ex_ids]
        self.ex_l.setText("، ".join(names[:4]) + (" …(+%d)" % (len(names) - 4) if len(names) > 4 else "") if names else T("لا أحد"))

    def save_net(self):
        if not self.need("automation"):
            return
        from .. import mobile
        nets, bad = mobile.parse_lan_nets(self.net_extra.text())
        if bad:
            return say(self, "شبكات غير صالحة أو واسعة جداً: %s\nاكتب الشبكة بصيغة 10.20.0.0/16 (لا تقبل أوسع من /8)." % "، ".join(bad), True, "الشبكة")
        extra = ", ".join(str(n) for n in nets)
        self.repo.set_setting("emp_net", "lan" if self.net_lan.isChecked() else "all")
        self.repo.set_setting("emp_lan_nets", extra)
        self.state().shield.log("config", "", "شبكة جوالات الموظفين: %s" % ("داخل الشركة فقط" if self.net_lan.isChecked() else "داخل + خارج"), "حُفظ",
                                ("شبكات إضافية: " + extra) if extra else "", by=getattr(self.win, "user_name", "") or "المدير")
        self.log("شبكة جوالات الموظفين"); say(self, "تم الحفظ.", False, "الشبكة")

    def add_exc(self):
        st = self.state(); devs = [(did, d) for did, d in st.emp_devices().items() if d.get("active") and not (d.get("pol") or {}).get("xok")]
        if not devs:
            return say(self, "لا توجد جوالات مرتبطة بدون استثناء.", False, "الاستثناء")
        items = ["%s — %s" % (d.get("name", ""), d.get("dev") or "") for _, d in devs]
        it, ok = QInputDialog.getItem(self, T("إضافة جهاز للاستثناء"), T("الجوال:"), items, 0, False)
        if not ok:
            return
        until, ok = QInputDialog.getText(self, T("مدة السماح"), T("مسموح حتى تاريخ (2027-12-31) — اتركه فارغاً = دائم:"))
        if not ok:
            return
        until = until.strip()
        if until:
            try:
                datetime.strptime(until, "%Y-%m-%d")
            except ValueError:
                return say(self, "التاريخ يجب أن يكون بالشكل 2027-12-31", True, "الاستثناء")
        did = devs[items.index(it)][0]; netlink.set_ext_exception(st, did, True, until)
        st.shield.log("policy", "", "استثناء جوال %s من «داخل الشركة فقط»" % devs[items.index(it)][1].get("name", ""), "سُمح من الخارج", ("حتى " + until) if until else "دائم",
                      by=getattr(self.win, "user_name", "") or "المدير")
        self._netgps_refresh()

    def del_exc(self):
        did = sel_data(self.xt)
        if did and ask(self, "إلغاء السماح من خارج الشركة لهذا الجوال؟"):
            netlink.set_ext_exception(self.state(), did, False); self._netgps_refresh()

    def paste_geo(self):
        t = QGuiApplication.clipboard().text().replace("،", ",").strip()
        try:
            a, b = [float(x) for x in t.split(",")[:2]]
            if not (-90 <= a <= 90 and -180 <= b <= 180):
                raise ValueError
        except ValueError:
            return say(self, "انسخ الإحداثيات من خرائط جوجل أولاً (مثل: 31.50412, 34.46658).", True, "الموقع")
        self.g_lat.setText("%.6f" % a); self.g_lon.setText("%.6f" % b)

    def pick_exempt(self):
        cur = netlink.gps_exempt(self.repo)
        d = QDialog(self); d.setWindowTitle(T("موظفون مستثنون من الـ GPS")); d.setLayoutDirection(Qt.RightToLeft); d.resize(420, 520); vv = QVBoxLayout(d)
        lst = QListWidget()
        for e in self.repo.emp_brief():          # 100.39.1
            it = QListWidgetItem("%s — %s" % (e["name_ar"], e["code"])); it.setData(Qt.UserRole, e["id"]); it.setFlags(it.flags() | Qt.ItemIsUserCheckable)
            it.setCheckState(Qt.Checked if e["id"] in cur else Qt.Unchecked); lst.addItem(it)
        vv.addWidget(lst); bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); vv.addWidget(bb)
        if d.exec() == QDialog.Accepted:
            ids = [lst.item(i).data(Qt.UserRole) for i in range(lst.count()) if lst.item(i).checkState() == Qt.Checked]
            self.repo.set_setting("geo_exempt", json.dumps(ids)); self._netgps_refresh()

    def save_gps(self):
        if not self.need("automation"):
            return
        r = self.repo; mode = next(k for k, rb in self.gps.items() if rb.isChecked())
        if mode != "off":
            try:
                a, b = float(self.g_lat.text()), float(self.g_lon.text())
                if not (-90 <= a <= 90 and -180 <= b <= 180):
                    raise ValueError
            except ValueError:
                return say(self, "اكتب موقع الشركة (خط العرض والطول) أولاً.", True, "الموقع")
            r.set_setting("geo_lat", "%.6f" % a); r.set_setting("geo_lon", "%.6f" % b)
        r.set_setting("geo_mode", mode); r.set_setting("geo_radius", self.g_rad.value()); r.set_setting("geo_nofake", "1" if self.t_fake.isChecked() else "0")
        self.log("موقع GPS لتطبيق الموظفين: %s" % mode); say(self, "تم الحفظ. التطبيق يطبّق الإعداد من البصمة التالية.", False, "الموقع")


# ================================================================== ربط جوال المدير
class MgrLinkPage(_Base):
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "ربط جوال المدير", "تطبيق المدير — من خارج النظام بأعلى درجة حماية")
        self.win = win; self._head.hide(); self.v.setSpacing(10); self.exp = 0
        self.v.addWidget(glassui.banner("🛡 ربط جوال المدير — كل شيء من شاشة واحدة", "① تجهيز الاتصال: البورتات والمايكروتك والتحديث التلقائي والفحص  ·  ② الرمز والكود والطلبات والجوالات", "shield"))
        body = QHBoxLayout(); body.setSpacing(12)
        c, cv = glassui.section("🔗 ربط جوال لمستخدم", None)
        c.setStyleSheet(c.styleSheet() + "QFrame#gsec{border:2px solid %s}" % NAVY)
        uh = QHBoxLayout(); uh.addWidget(QLabel(T("👤 حساب المستخدم:"))); self.user = QComboBox(); self.user.currentIndexChanged.connect(self._user_info); uh.addWidget(self.user, 1)
        self.role_chip = chip("—", GOLD2, NAVY); uh.addWidget(self.role_chip); self.timer_chip = chip("—", "#7D5C0E", "#FBF1D6"); uh.addWidget(self.timer_chip); cv.addLayout(uh)
        self.steps = stepper([("الرمز" if get_lang() != "en" else "QR code", "يمسحه بتطبيق المدير"), ("كود 8 أحرف", "صالح 3 دقائق"), ("كلمة سر الحساب", "على الجوال"), ("موافقة المالك", "هنا")]); cv.addWidget(self.steps)
        mode = QHBoxLayout(); self.modes = {}
        for k, t in (("auto", "🔄 تلقائي"), ("lan", "📶 داخل الشركة"), ("ext", "🌐 من الخارج")):
            rb = QRadioButton(T(t)); mode.addWidget(rb); self.modes[k] = rb
        self.modes["auto"].setChecked(True); mode.addStretch()
        mode.addWidget(icon_btn("🔳 إنشاء الرمز والكود", self.make, "key", "", "", perm="automation", primary=True)); mode.addWidget(icon_btn("👁 إخفاء الكود", lambda: self.code.toggle(), "lock", "", "")); cv.addLayout(mode)
        qrw = QHBoxLayout(); qrw.setSpacing(18)
        qcol = QVBoxLayout(); qcol.addWidget(chip("① امسح بتطبيق المدير", GOLD2, NAVY), 0, Qt.AlignCenter)
        self.qr = QLabel(); self.qr.setFixedSize(220, 220); self.qr.setAlignment(Qt.AlignCenter); self.qr.setStyleSheet("background:#fff;border:2px solid %s;border-radius:18px" % NAVY); qcol.addWidget(self.qr); qrw.addLayout(qcol)
        ccol = QVBoxLayout(); ccol.addWidget(chip("② كود التحقق — للمدير فقط", "#7D5C0E", "#FBF1D6"), 0, Qt.AlignCenter)
        self.code = CodeBox(); ccol.addWidget(self.code)
        for ic, t in (("🔒", "بعد الكود يُطلب اسم المستخدم وكلمة سر حسابه في البرنامج على الجوال"), ("👆", "ثم قفل التطبيق برمز وبالبصمة أو الوجه"),
                      ("⛔", "أي خطأ في الكود أو كلمة السر 3 مرات = حظر + إشعار فوري")):
            w, _ = row_item(ic, t); ccol.addWidget(w)
        qrw.addLayout(ccol, 1); cv.addLayout(qrw)
        pf, pv = glassui.section("🔔 طلبات ربط بانتظار موافقتك", None)
        pf.setStyleSheet(pf.styleSheet() + "QFrame#gsec{background:%s;border:1px solid #E3C77F}" % IVORY)
        self.pend = make_tbl(["الجوال", "الحساب", "العنوان", "الجهاز"], [0, 3]); self.pend.setMaximumHeight(140); pv.addWidget(self.pend)
        pb = QHBoxLayout()
        ok = icon_btn("✓ موافقة وربط", lambda: self.decide(True), "check", "", "", perm="automation", primary=True); pb.addWidget(ok)
        no = icon_btn("✖ رفض وحظر", lambda: self.decide(False, ban=True), "ban", "", "", perm="automation"); no.setStyleSheet("QPushButton{background:#C0362C;color:#fff;border-radius:12px;padding:8px 14px;font-weight:800}"); pb.addWidget(no)
        pb.addWidget(icon_btn("رفض فقط", lambda: self.decide(False), "ban", "", "", perm="automation")); pb.addStretch(); pv.addLayout(pb); cv.addWidget(pf)
        sh, shv = glassui.section("🚪 ما يظهر في جوال هذا المدير", None, "تُختار قبل الموافقة")
        g = QGridLayout(); self.perm = {}
        from .. import mobile
        icons = {"live": "📊", "employees": "👥", "requests": "🔔", "reports": "📈", "payroll": "💰", "announce": "📣", "limits": "⏱", "server": "🖥", "security": "🛡", "devices": "👆", "punch": "✍️", "backup": "💾"}
        for i, (k, n) in enumerate(mobile.MGR_PERMS):
            cb = QCheckBox("%s  %s" % (icons.get(k, "•"), T(n))); cb.setChecked(True); g.addWidget(cb, i // 3, i % 3); self.perm[k] = cb
        shv.addLayout(g); cv.addWidget(sh)
        body.addWidget(c, 6)
        side = QVBoxLayout(); side.setSpacing(12)
        lf, lv = glassui.section("🛡 الطبقات الأربع لجوال المدير", None)
        self.layer = []
        for ic, t, sub in (("🔳", "1. رمز QR", "عنوان السيرفر + بصمة الشهادة"), ("🔑", "2. كود 8 أحرف", "مرة واحدة · صلاحية قصيرة"),
                           ("🔒", "3. كلمة سر حساب المدير", "نفس حسابه في البرنامج"), ("✅", "4. موافقة المالك", "من هذه الشاشة")):
            w, _ = row_item(ic, t, sub); st = chip("—", "#4B5563", "#EEF0F3"); w.layout().addWidget(st); lv.addWidget(w); self.layer.append(st)
        side.addWidget(lf)
        df, dv = glassui.section("📱 جوالات المدراء المرتبطة", None)
        self.devs = make_tbl(["الجوال", "الحساب", "طريقة الربط", "آخر ظهور"], [0, 2]); self.devs.setMinimumHeight(220); dv.addWidget(self.devs)
        db = QHBoxLayout(); db.addWidget(icon_btn("🔐 الصلاحيات", self.edit_perms, "lock", "", "", perm="automation")); db.addWidget(icon_btn("🔑 كود استرجاع", self.reset_code, "key", "", "", perm="automation"))
        db.addWidget(icon_btn("✂ فصل", self.unlink, "trash", "", "", perm="automation")); dv.addLayout(db); side.addWidget(df)
        xf, xv = glassui.section("🔒 حماية إضافية للمدير", None)
        self.t_acc = toggle("🔒 كلمة سر الحساب إلزامية", "mgr_pair_account", repo); self.t_vc = toggle("🔑 كود 8 أحرف إلزامي", "pair_vcode", repo)
        self.t_idle = toggle("⏳ فصل إذا لم يُستخدم 30 يوماً", "mgr_idle_unlink", repo, "0")
        for t in (self.t_acc, self.t_vc, self.t_idle):
            t.toggled.connect(lambda val, tt=t: self.repo.set_setting(tt._key, "1" if val else "0")); xv.addWidget(t)
        nl = QLabel("🔔 " + T("إشعار فوري عند الدخول من عنوان جديد — مفعّل دائماً")); nl.setStyleSheet("color:#1F7A55;font-weight:700"); xv.addWidget(nl)
        side.addWidget(xf); side.addStretch()
        sw = QWidget(); sw.setLayout(side); body.addWidget(sw, 4)
        self._tabs(("🌐  ① الاتصال والبورتات", "🔗  ② الربط والجوالات"), (self._conn, body))
        # 100.37.1: كل ثانية بس والصفحة ظاهرة (كان يعيد بناء جدولي الطلبات والجوالات كل ثانية حتى والصفحة مسكّرة)
        self.tm = theme.vis_timer(self, 1000, self.tick)

    def refresh(self):
        cur = self.user.currentData(); self.user.blockSignals(True); self.user.clear(); self.user.addItem(T("— أي حساب (يكتبه المدير على الجوال) —"), "")
        for u in self.repo.db.q("SELECT username, full_name, role FROM users WHERE active=1 ORDER BY full_name"):
            u = dict(u); self.user.addItem("%s — %s" % (u.get("full_name") or u["username"], u["username"]), u["username"])
        if cur and self.user.findData(cur) >= 0:
            self.user.setCurrentIndex(self.user.findData(cur))
        self.user.blockSignals(False); self._user_info()
        from .. import mobile
        if self.repo.setting("mgr_idle_unlink", "0") == "1":
            mobile.unlink_idle(self.state(), 30)
        self._conn_refresh(); self.tick()

    def _user_info(self):
        u = self.user.currentData()
        if not u:
            set_chip(self.role_chip, "الصلاحيات تُختار أدناه", "navy"); return
        r = self.repo.db.one("SELECT role, perms FROM users WHERE username=?", (u,)); r = dict(r) if r else {}
        set_chip(self.role_chip, "مدير عام · كل الصلاحيات" if (r.get("perms") or "") == "*" else "صلاحيات محددة", "navy")

    def _mode(self):
        return next(k for k, rb in self.modes.items() if rb.isChecked())

    def make(self):
        if not self.need("automation"):
            return
        s = self.ready()
        if not s:
            return
        mode = self._mode()
        if mode == "ext" and self.repo.setting("mobile_public", "0") != "1":
            return say(self, "الوصول الخارجي مغلق — جهّزه من التبويب «① الاتصال والبورتات».", True, "ربط جوال المدير")
        try:
            s.qr_payload("00000000", mode)
        except ValueError as ex:
            return say(self, str(ex), True, "ربط جوال المدير")
        code = s.state.new_code(user=self.user.currentData() or None); self.exp = s.state.code_exp
        payload = s.qr_payload(code, mode); pm = qr_pixmap(payload, 210)
        if pm:
            self.qr.setPixmap(pm.scaled(208, 208, Qt.KeepAspectRatio, Qt.SmoothTransformation))
        self.code.set(s.state.vcode if self.repo.setting("pair_vcode", "1") == "1" else ""); self.steps.set(2)
        self.shield().log("link", "", "إنشاء رمز + كود ربط جوال مدير %s" % (self.user.currentData() or ""), "أُنشئ", "صالح %d دقائق" % max(1, (self.exp - s.state.now()) // 60),
                          by=getattr(self.win, "user_name", "") or "المالك")
        self.log("إنشاء رمز وكود ربط جوال مدير")

    def tick(self):
        s = self.srv(); st = s.state if s else self.state()
        if s and st.code and self.exp:
            left = int(self.exp - st.now()); set_chip(self.timer_chip, "⏱ ينتهي بعد %02d:%02d" % (max(0, left) // 60, max(0, left) % 60), "warn")
            set_chip(self.layer[0], "✓", "ok"); set_chip(self.layer[1], ("خطأ %d من 3" % st.vbad) if st.vbad else "الآن", "bad" if st.vbad else "warn")
        else:
            set_chip(self.timer_chip, "—", "gray")
        pend = st.pending_list() if s else []
        psel = sel_data(self.pend)
        put_rows(self.pend, [("📱 " + p["name"], p.get("user_name") or p.get("user") or "—", p["ip"], p.get("dev", "")) for p in pend], [p["pair_id"] for p in pend])
        ids_p = [p["pair_id"] for p in pend]
        if psel in ids_p:
            self.pend.selectRow(ids_p.index(psel))
        elif len(ids_p) == 1:
            self.pend.selectRow(0)
        self._pair_defaults(st, sel_data(self.pend) if pend else None)
        if pend:
            self.steps.set(4); [set_chip(self.layer[i], "✓", "ok") for i in range(3)]; set_chip(self.layer[3], "بانتظارك", "warn")
        devs = st.devices(); rows, ids = [], []
        for did, d in devs.items():
            if d.get("active"):
                rows.append(("📱 " + d["name"], d.get("user_name") or d.get("user") or "—", d.get("how", "QR + كود"), seen_rtt(d))); ids.append(did)
        cur = sel_data(self.devs); put_rows(self.devs, rows, ids)
        if cur in ids:
            self.devs.selectRow(ids.index(cur))

    def _pair_defaults(self, st, pid):
        """100.30.1 (F16): عند اختيار طلب ربط تُعلَّم صلاحيات حسابه المرتبط فقط (لا الكل كما كان)؛ بلا حساب: المجموعة الآمنة.
        المالك يستطيع إلغاء ما يشاء قبل الموافقة؛ وما يزيد على صلاحيات الحساب يُضاف لاحقاً من زر «الصلاحيات»."""
        if pid == getattr(self, "_pd_for", None):
            return
        self._pd_for = pid
        if not pid:
            return
        d = st.pair_defaults(pid)
        for k, c in self.perm.items():
            c.setChecked(k in d["perms"]); c.setEnabled(not d["cap"] or k in d["perms"])

    def decide(self, ok, ban=False):
        s = self.srv(); pid = sel_data(self.pend)
        if not (s and pid):
            return say(self, "اختر طلباً من القائمة.", False)
        p = s.state.pending.get(pid, {})
        self._pair_defaults(s.state, pid)
        if not s.state.decide(pid, ok, [k for k, c in self.perm.items() if c.isChecked()] if ok else None):     # 100.30.1: تُحفظ مع الربط نفسه
            self.tick(); return say(self, "انتهت مهلة طلب الربط (3 دقائق) — اطلب من الجوال المحاولة من جديد.", False)     # 100.37.1
        by = getattr(self.win, "user_name", "") or "المالك"
        if ok:
            self._pd_for = None
            for c in self.perm.values():
                c.setEnabled(True)
            self.steps.set(5); set_chip(self.layer[3], "✓", "ok"); self.code.set(""); self.qr.clear()
        else:
            s.state.shield.log("link", p.get("ip", ""), "رفض ربط جوال مدير %s" % p.get("name", ""), "رُفض" + (" وحُظر" if ban else ""), "بقرار المالك", by=by)
            if ban and p.get("ip") and not SH.in_nets(p["ip"], SH.SAFE_NETS):
                s.state.shield.ban(p["ip"], "manual", "رفض طلب ربط جوال مدير", by=by)
        self.tick()

    def edit_perms(self):
        from .. import mobile
        did = sel_data(self.devs); st = self.state(); dev = st.devices().get(did)
        if not dev:
            return say(self, "اختر جوالاً.", False)
        cur = mobile.dev_perms(dev)
        d = QDialog(self); d.setWindowTitle(T("صلاحيات الجوال") + " — " + dev.get("name", "")); d.setLayoutDirection(Qt.RightToLeft); vv = QVBoxLayout(d); boxes = {}
        for k, label in mobile.MGR_PERMS:
            c = QCheckBox(T(label)); c.setChecked(k in cur); vv.addWidget(c); boxes[k] = c
        bb = QDialogButtonBox(QDialogButtonBox.Save | QDialogButtonBox.Cancel); bb.accepted.connect(d.accept); bb.rejected.connect(d.reject); vv.addWidget(bb)
        if d.exec() == QDialog.Accepted:
            st.set_perms(did, [k for k, c in boxes.items() if c.isChecked()]); self.tick()

    def reset_code(self):
        did = sel_data(self.devs); s = self.srv()
        if not (did and s):
            return say(self, "اختر جوالاً (والخادم يعمل).", False)
        code = s.state.reset_code(did)
        if code:
            say(self, "كود استرجاع كلمة سر التطبيق (صالح 10 دقائق، لمرة واحدة):\n\n        %s  %s\n\nأعطه لصاحب الجوال فقط بعد التأكد من هويته." % (code[:len(code) // 2], code[len(code) // 2:]), False, "كود الاسترجاع")

    def unlink(self):
        did = sel_data(self.devs); st = self.state(); d = st.devices().get(did)
        if d and ask(self, "فصل جوال %s؟" % d["name"]):
            st.revoke(did); st.shield.log("link", d.get("ip", ""), "فصل جوال مدير %s" % d["name"], "فُصل", "بقرار المالك", by=getattr(self.win, "user_name", "") or "المالك"); self.tick()

    # ================================================================ ① الاتصال (100.25.0)
    def _conn(self, bv):
        r = self.repo
        row = QHBoxLayout(); row.setSpacing(12); bv.addLayout(row)
        left = QVBoxLayout(); left.setSpacing(12); right = QVBoxLayout(); right.setSpacing(12)
        # ---- البورتات
        f, v = glassui.section("🔌 البورتات — غيّرها من هنا", None, "عند الحفظ تنتقل لجدار ويندوز والمايكروتك والخادم تلقائياً")
        f.setStyleSheet(f.styleSheet() + "QFrame#gsec{border:2px solid %s}" % GOLD)
        g = QGridLayout(); g.setHorizontalSpacing(8)
        self.p_int = QSpinBox(); self.p_int.setRange(1024, 65535); self.p_ext = QSpinBox(); self.p_ext.setRange(1024, 65535)
        for w in (self.p_int, self.p_ext):
            w.setStyleSheet("font-size:16px;font-weight:900;padding:4px"); w.setMinimumWidth(110)
        g.addWidget(QLabel(T("🖥 بورت البرنامج (داخلي)")), 0, 0); g.addWidget(self.p_int, 0, 1)
        g.addWidget(icon_btn("بورت عشوائي آمن", lambda: self.p_int.setValue(netlink.random_port((self.p_ext.value(),))), "refresh", "", ""), 0, 2)
        g.addWidget(QLabel(T("🌐 البورت الخارجي")), 1, 0); g.addWidget(self.p_ext, 1, 1)
        g.addWidget(icon_btn("توليد", lambda: self.p_ext.setValue(netlink.random_port((self.p_int.value(),))), "refresh", "", ""), 1, 2); g.setColumnStretch(3, 1)
        v.addLayout(g)
        info = QLabel(T("عند الحفظ يتم تلقائياً: ① نقل قاعدة جدار ويندوز للبورت الجديد وإغلاق القديم ② تحديث تحويل البورت في المايكروتك "
                        "③ إعادة تشغيل الخادم ④ الرموز الجديدة تحمل البورت الجديد"))
        info.setWordWrap(True); info.setStyleSheet("background:#F2FAF6;border:1px solid #CDEBDC;border-radius:12px;padding:8px;color:#1F5F45"); v.addWidget(info)
        sb = QHBoxLayout(); sb.addWidget(icon_btn("✓ حفظ وتطبيق على كل شيء", self.save_ports, "check", "", "", perm="automation", primary=True)); sb.addStretch(); v.addLayout(sb)
        left.addWidget(f)
        # ---- طريقة الاتصال + المايكروتك
        f2, v2 = glassui.section("📶 طريقة الاتصال والمايكروتك", None, "RouterOS 7 · خدمة www-ssl")
        mh = QHBoxLayout(); self.cmode = {}
        for k, t in (("mt", "📡 عبر المايكروتك"), ("manual", "✋ فتحت البورت بنفسي"), ("upnp", "🔄 راوتر عادي (UPnP)"), ("lan", "📶 داخل الشركة فقط")):
            rb = QRadioButton(T(t)); rb.setStyleSheet("font-weight:800"); mh.addWidget(rb); self.cmode[k] = rb
        mh.addStretch(); self.mt_chip = chip("—", "#4B5563", "#EEF0F3"); mh.addWidget(self.mt_chip); v2.addLayout(mh)
        g2 = QGridLayout(); g2.setHorizontalSpacing(8)
        self.mt_host = QLineEdit(); self.mt_api = QSpinBox(); self.mt_api.setRange(1, 65535); self.mt_user = QLineEdit(); self.mt_pass = QLineEdit()
        self.mt_pass.setEchoMode(QLineEdit.Password); self.mt_pass.setPlaceholderText(T("اتركها فارغة للإبقاء على المحفوظة"))
        for w in (self.mt_host, self.mt_user, self.mt_pass):
            w.setLayoutDirection(Qt.LeftToRight)
        for i, (lab, w) in enumerate((("📶 العنوان", self.mt_host), ("🔌 بورت الـ API", self.mt_api), ("👤 المستخدم", self.mt_user), ("🔑 كلمة السر", self.mt_pass))):
            g2.addWidget(QLabel(T(lab)), i // 2, (i % 2) * 2); g2.addWidget(w, i // 2, (i % 2) * 2 + 1)
        v2.addLayout(g2)
        b2 = QHBoxLayout()
        b2.addWidget(icon_btn("🔍 اكتشاف المايكروتك", self.mt_discover, "refresh", "", "")); b2.addWidget(icon_btn("🔌 اختبار الدخول", self.mt_test, "check", "", ""))
        b2.addWidget(icon_btn("📋 نسخ الأوامر", self.mt_copy, "list", "", ""))
        b2.addWidget(icon_btn("🔐 إعادة ضبط تثبيت الشهادة", self.mt_reset_pin, "refresh", "", "", perm="automation")); b2.addStretch(); v2.addLayout(b2)
        # 100.30.1: كلمة السر محلية على هذا الجهاز فقط، وبصمة شهادة الراوتر مثبّتة بعد أول دخول ناجح
        self.mt_pin_lbl = QLabel(""); self.mt_pin_lbl.setWordWrap(True); self.mt_pin_lbl.setStyleSheet("color:#5F6577;font-size:11px"); v2.addWidget(self.mt_pin_lbl)
        go = icon_btn("⚡ تطبيق طريقة الاتصال المختارة", self.apply_mode, "power", "", "", perm="automation", primary=True)
        go.setMinimumHeight(44); v2.addWidget(go)
        v2.addWidget(QLabel("<b>%s</b>" % T("🔁 التحديث التلقائي")))
        self.t_ipw = toggle("🌐 متابعة الـ IP الخارجي كل 5 دقائق، وعند تغيّره يتحدث كل شيء", "nl_ipwatch", r)
        self.t_heal = toggle("🛠 إصلاح ذاتي: إذا انحذفت قاعدة من المايكروتك يرجعها البرنامج", "nl_heal", r)
        self.t_nnote = toggle("🔔 إشعار للمدير عند أي تغيير أو فشل", "nl_notify", r)
        for t in (self.t_ipw, self.t_heal, self.t_nnote):
            t.toggled.connect(lambda val, tt=t: self.repo.set_setting(tt._key, "1" if val else "0")); v2.addWidget(t)
        pn = QLabel("✓ " + T("عند تغيير البورت ← تتحدث قاعدة التحويل والحماية في المايكروتك دائماً")); pn.setStyleSheet("color:#1F7A55;font-weight:700"); v2.addWidget(pn)
        self.conn_msg = QLabel(""); self.conn_msg.setWordWrap(True); self.conn_msg.setTextFormat(Qt.RichText); v2.addWidget(self.conn_msg)
        left.addWidget(f2); left.addStretch()
        # ---- الحالة الآن
        f3, v3 = glassui.section("🌐 الحالة الآن", None)
        kr = QHBoxLayout(); kr.setSpacing(8)
        self.s_ip, self.s_pt, self.s_last = QLabel(), QLabel(), QLabel()
        for w in (self.s_ip, self.s_pt, self.s_last):
            w.setTextFormat(Qt.RichText); w.setStyleSheet("background:#F7F4EC;border-radius:12px;padding:8px 10px"); kr.addWidget(w, 1)
        v3.addLayout(kr)
        v3.addWidget(QLabel("<b>%s</b>" % T("📝 سجل التحديث التلقائي")))
        self.nlog = QListWidget(); self.nlog.setMinimumHeight(150); self.nlog.setStyleSheet("QListWidget{background:transparent;border:none}QListWidget::item{border-bottom:1px dashed #E5DFD0;padding:5px}")
        v3.addWidget(self.nlog); right.addWidget(f3)
        # ---- الفحص الشامل
        f4, v4 = glassui.section("✅ فحص شامل — يتأكد البرنامج من كل خطوة", None)
        self.chk = QListWidget(); self.chk.setMinimumHeight(260); self.chk.setWordWrap(True)
        self.chk.setStyleSheet("QListWidget{background:transparent;border:none}QListWidget::item{border-bottom:1px dashed #E5DFD0;padding:6px}"); v4.addWidget(self.chk)
        cb = QHBoxLayout(); cb.addWidget(icon_btn("فحص الآن", self.run_check, "refresh", "", ""))
        cb.addWidget(icon_btn("⚡ إصلاح كل المشاكل تلقائياً", self.run_fix, "power", "", "", perm="automation", primary=True)); cb.addStretch(); v4.addLayout(cb)
        right.addWidget(f4); right.addStretch()
        lw = QWidget(); lw.setLayout(left); rw = QWidget(); rw.setLayout(right); row.addWidget(lw, 1); row.addWidget(rw, 1)

    def _conn_refresh(self):
        r = self.repo
        self.p_int.setValue(netlink.int_port(r)); self.p_ext.setValue(netlink.ext_port(r))
        self.mt_host.setText(r.setting("mt_host", "")); self.mt_user.setText(r.setting("mt_user", "aurex-api") or "aurex-api"); self.mt_api.setValue(int(r.num_setting("mt_port", 443) or 443))
        em = r.setting("ext_mode", "")
        mode = "lan" if r.setting("ext_on", "0") != "1" else ("mt" if netlink.mt_on(r) else ("upnp" if em == "upnp" else "manual"))
        self.cmode[mode].setChecked(True)
        for t, d in ((self.t_ipw, "1"), (self.t_heal, "1"), (self.t_nnote, "1")):
            t.blockSignals(True); t.setChecked(r.setting(t._key, d) == "1"); t.blockSignals(False)
        set_chip(self.mt_chip, ("📶 " + r.setting("mt_host", "")) if netlink.mt_on(r) else "المايكروتك غير مربوط", "ok" if netlink.mt_on(r) else "gray")
        self._pin_refresh()
        self._conn_status()
        if not getattr(self, "_checked", False) and self.srv():
            self._checked = True; QTimer.singleShot(300, self.run_check)          # فحص تلقائي أول مرة تُفتح الشاشة

    def _conn_status(self):
        r = self.repo
        box = lambda cap, val: "<span style='color:%s;font-size:11.5px'>%s</span><br><b style='font-family:Consolas;font-size:15px'>%s</b>" % (theme.ink("#5F6577"), T(cap), val)
        self.s_ip.setText(box("IP الخارجي", netlink.ext_host(r) or "—")); self.s_pt.setText(box("البورت الخارجي ← الداخلي", "\u200e%d → %d" % (netlink.ext_port(r), netlink.int_port(r))))
        self.s_last.setText(box("آخر فحص", (r.setting("nl_last_check", "") or "—")[5:16] or "—"))
        self.nlog.clear()
        for x in netlink.log_rows(r)[:30]:
            self.nlog.addItem("%s  %s   %s" % ({True: "✅", False: "❌", None: "⚠️"}.get(x.get("ok"), "•"), x.get("t", "")[5:], x.get("text", "")))

    def _save_mt(self):
        r = self.repo
        r.set_setting("mt_host", self.mt_host.text().strip()); r.set_setting("mt_user", self.mt_user.text().strip()); r.set_setting("mt_port", self.mt_api.value())
        if self.mt_pass.text():
            SH.set_mt_password(r, self.mt_pass.text()); self.mt_pass.clear()     # 100.30.1: محلياً (DPAPI)، لا في القاعدة المشتركة

    def _pin_refresh(self):
        pin = SH.mt_pin_info()
        self.mt_pin_lbl.setText(T("🔐 شهادة الراوتر المثبّتة: %s:%s — %s") % (pin.get("host", ""), pin.get("port", ""), SH.fp_text(pin.get("fp", ""))[:47] + "…")
                                if pin else T("🔐 لم تُثبَّت شهادة الراوتر بعد — تُثبَّت تلقائياً عند أول دخول ناجح. كلمة السر محفوظة على هذا الجهاز فقط."))

    def mt_reset_pin(self):
        pin = SH.mt_pin_info()
        if not pin:
            return say(self, "لا توجد شهادة مثبّتة — ستُثبَّت عند أول دخول ناجح.", False, "المايكروتك")
        if not ask(self, "إعادة ضبط تثبيت شهادة الراوتر؟\nافعل هذا فقط إن غيّرت الراوتر أو عنوانه أو شهادته بنفسك.\n"
                         "الاتصال التالي سيثق بالشهادة التي يقدّمها الراوتر وقتها."):
            return
        SH.mt_pin_reset(); self._pin_refresh()
        try:
            self.repo.audit(self._by(), "إعادة ضبط تثبيت شهادة المايكروتك")
        except Exception:
            pass

    def _by(self):
        return getattr(self.win, "user_name", "") or "المدير"

    def _restart(self):
        return self.win.apply_mobile() if self.win else ""

    def _show(self, res, title):
        self.conn_msg.setText("<b>%s</b><br>" % T(title) + "<br>".join("%s %s %s" % ("✅" if ok else ("➖" if ok is None else "❌"), T(n), ("— " + T(m)) if m else "") for n, ok, m in res))

    def save_ports(self):
        if not self.need("automation"):
            return
        a, b = self.p_int.value(), self.p_ext.value()
        if (a, b) == (netlink.int_port(self.repo), netlink.ext_port(self.repo)):
            return say(self, "البورتات لم تتغير.", False, "البورتات")
        if not ask(self, "تغيير البورتات إلى: داخلي %d ، خارجي %d ؟\nسيُنقل جدار ويندوز والمايكروتك ويُعاد تشغيل الخادم. الجوالات المرتبطة من داخل الشركة تحتاج رمزاً جديداً." % (a, b)):
            return
        r = self.repo; sh = self.shield(); by = self._by(); self.conn_msg.setText(T("⏳ جارِ التطبيق على كل شيء…"))

        def work():
            return netlink.set_ports(r, a, b, shield=sh, by=by)

        def done(res, err):
            if err:
                self.conn_msg.setText("❌ " + T(str(err))); return
            err2 = self._restart()
            res.append(("إعادة تشغيل الخادم", not err2, err2 or "يعمل على %d" % a))
            self._show(res, "تغيير البورتات"); self.log("تغيير بورتات الجوال: %d / %d" % (a, b)); self._conn_refresh()
        run_bg(self, work, done)

    def mt_discover(self):
        from .. import mobile
        lan = mobile.lan_ip(); gw = ".".join(lan.split(".")[:3]) + ".1"
        self.conn_msg.setText(T("⏳ جارِ البحث عن المايكروتك على %s …") % gw)

        def work():
            for cand in [gw] + [".".join(lan.split(".")[:3]) + ".254"]:
                try:
                    import socket
                    with socket.create_connection((cand, self.mt_api.value()), 2.0):
                        return cand
                except OSError:
                    continue
            return ""

        def done(h, err):
            if h:
                self.mt_host.setText(h); self.conn_msg.setText("✅ " + T("وُجد راوتر يرد على %s:%d — اكتب المستخدم وكلمة السر واضغط «اختبار الدخول»") % (h, self.mt_api.value()))
            else:
                self.conn_msg.setText("❌ " + T("لم يُعثر على المايكروتك — تأكد أن خدمة www-ssl مفعّلة (IP ← Services) واكتب العنوان يدوياً"))
        run_bg(self, work, done)

    def mt_test(self):
        self._save_mt(); r = self.repo; self.conn_msg.setText(T("⏳ جارِ الدخول…"))

        def done(res, err):
            if err:
                set_chip(self.mt_chip, "فشل الدخول", "bad"); self.conn_msg.setText("❌ " + T(str(err))); return
            set_chip(self.mt_chip, "🔌 متصل · RouterOS %s" % res["version"], "ok"); self.conn_msg.setText("✅ %s · %s · %s" % (T("الدخول ناجح"), res.get("board", ""), res.get("uptime", "")))
            self._pin_refresh()
        run_bg(self, lambda: SH.MikroTik.from_repo(r).test(), done)

    def mt_copy(self):
        self._save_mt(); r = self.repo
        from .. import mobile
        lan = mobile.lan_ip()
        txt = SH.mt_script(netlink._lan_net(r, lan), r.setting("mt_server", "") or lan, self.p_int.value(), self.p_ext.value(), None, True)
        QGuiApplication.clipboard().setText(txt)
        d = QDialog(self); d.setWindowTitle(T("أوامر المايكروتك")); d.resize(820, 560); vv = QVBoxLayout(d)
        vv.addWidget(QLabel(T("نُسخت للحافظة ✔ — الصقها في Winbox ← New Terminal:")))
        te = QPlainTextEdit(txt); te.setReadOnly(True); te.setLayoutDirection(Qt.LeftToRight); te.setStyleSheet("font-family:Consolas;font-size:12px"); vv.addWidget(te)
        bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(d.reject); vv.addWidget(bb); d.exec()

    def apply_mode(self):
        if not self.need("automation"):
            return
        self._save_mt(); r = self.repo; sh = self.shield(); by = self._by()
        mode = next(k for k, rb in self.cmode.items() if rb.isChecked())
        if mode == "lan" and not ask(self, "إغلاق الوصول من خارج الشركة؟\nجوالات داخل الشركة تبقى تعمل."):
            return
        self.conn_msg.setText(T("⏳ جارِ التطبيق…"))

        def work():
            if mode == "mt":
                return netlink.connect_mikrotik(r, shield=sh, by=by)
            if mode == "manual":
                return netlink.manual_forward(r, shield=sh, by=by)
            if mode == "upnp":
                r.set_setting("shield_mt", "0") if not r.setting("mt_host", "") else None
                rep = extaccess.enable(r, "upnp", netlink.ext_port(r), r.setting("ext_ddns", ""), r.secret("ddns_token") or "")
                out = [("فتح البورت على الراوتر (UPnP)", bool(rep.get("ok")), rep.get("address", "") or "؛ ".join(rep.get("steps", []))[:200])]
                if rep.get("public"):
                    r.set_setting("nl_last_ip", rep["public"])
                res = SH.win_apply(r, netlink.int_port(r), shield=sh, by=by) if netsys.is_windows() else []
                if res:
                    out.append(("جدار ويندوز", all(o for _, o, _ in res), "؛ ".join(m for _, o, m in res if not o)[:160]))
                netlink.log(r, all(o for _, o, _ in out), "تفعيل الوصول الخارجي عبر UPnP")
                return out
            extaccess.disable(r); SH.win_close_mobile(r, shield=sh, by=by, reason="داخل الشركة فقط")
            out = [("إغلاق الوصول الخارجي", True, "")]
            if netlink.mt_on(r):
                try:
                    mt = SH.MikroTik.from_repo(r)
                    for x in mt._req("GET", "ip/firewall/nat") or []:
                        if str(x.get("comment", "")).startswith("AUREX"):
                            mt._req("DELETE", "ip/firewall/nat/%s" % x[".id"])
                    out.append(("حذف التحويل من المايكروتك", True, ""))
                except ValueError as e:
                    out.append(("حذف التحويل من المايكروتك", False, str(e)[:120]))
            sh.log("access", "", "إغلاق الوصول الخارجي", "أُغلق", "داخل الشركة فقط — بقرار المدير", by=by)
            netlink.log(r, True, "داخل الشركة فقط: أُغلق الوصول الخارجي")
            return out

        def done(res, err):
            if err:
                self.conn_msg.setText("❌ " + T(str(err))); return
            err2 = self._restart()
            if err2:
                res.append(("خادم الجوال", False, err2))
            self._show(res, {"mt": "المايكروتك", "manual": "تحويل يدوي", "upnp": "الراوتر (UPnP)", "lan": "داخل الشركة فقط"}[mode]); self.log("تجهيز اتصال الجوال: %s" % mode)
            self._conn_refresh(); self.run_check()
        run_bg(self, work, done)

    def run_check(self):
        r = self.repo; s = self.srv(); self.chk.clear(); self.chk.addItem(T("⏳ جارِ الفحص…"))

        def done(rows, err):
            self.chk.clear()
            if err:
                self.chk.addItem("❌ " + str(err)); return
            for x in rows:
                ic = {True: "✅", False: "❌", None: "➖"}[x["ok"]]
                txt = "%s  %s%s" % (ic, T(x["title"]), ("   ·  " + x["detail"]) if x["detail"] else "")
                if x["fix"]:
                    txt += "\n      🛠 " + T(x["fix"])
                it = QListWidgetItem(txt)
                if x["ok"] is False:
                    it.setForeground(QColor("#C0362C"))
                self.chk.addItem(it)
            self._conn_status()
        run_bg(self, lambda: netlink.check(r, s), done)

    def run_fix(self):
        if not self.need("automation"):
            return
        r = self.repo; sh = self.shield(); by = self._by(); self.conn_msg.setText(T("⏳ جارِ الإصلاح…"))
        r.set_setting("mobile_enabled", "1"); err = self._restart()

        def done(res, e2):
            if e2:
                self.conn_msg.setText("❌ " + T(str(e2))); return
            res.insert(0, ("خادم الجوال", not err, err or "يعمل"))
            self._show(res, "إصلاح تلقائي"); self.run_check()
        run_bg(self, lambda: netlink.fix_all(r, shield=sh, by=by), done)
