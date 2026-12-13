"""100.24.0: صفحات جدار حماية AUREX وربط الجوالات (حسب التصميم المعتمد).

  - «جدار الحماية»: نظرة عامة (تفعيل وحماية بضغطة واحدة)، الإعدادات المتقدمة (قاعدة الحظر، كود التحقق، جدار ويندوز،
    المايكروتك، العناوين الموثوقة)، السجل والحظر، وجدار كل جهاز.
  - «ربط جوال الموظف»: شاشة كاملة لكل الموظفين — رمز QR + كود تحقق من 8 أحرف + ما يُفتح له.
  - «ربط جوال المدير»: لحسابات مستخدمي البرنامج — الرمز + الكود + كلمة سر الحساب + موافقة المالك.
"""
import csv, json
from datetime import datetime
from PySide6.QtCore import Qt, QTimer, QSize
from PySide6.QtGui import QColor, QGuiApplication, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QAbstractItemView, QButtonGroup, QCheckBox, QComboBox, QDialog, QDialogButtonBox, QFileDialog, QFrame, QGridLayout,
                               QHBoxLayout, QHeaderView, QInputDialog, QLabel, QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton,
                               QRadioButton, QScrollArea, QSpinBox, QStackedWidget, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget)
from .. import appctl, extaccess, shield as SH
from ..i18n import T
from . import glassui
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


def chip(text, fg="#1F7A55", bg="#E3F4EC"):
    l = QLabel(T(text)); l.setStyleSheet("background:%s;color:%s;border-radius:10px;padding:3px 10px;font-weight:800;font-size:12px" % (bg, fg)); return l


def set_chip(l, text, kind="ok"):
    fg, bg = {"ok": ("#1F7A55", "#E3F4EC"), "warn": ("#9A7212", "#FBF1D6"), "bad": ("#C0362C", "#FDECEC"), "info": ("#2F5FA8", "#E4EEFB"),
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
        f, v = glassui.section("📱 تفعيل الجوال من خارج الشركة", None)
        f.setStyleSheet(f.styleSheet() + "QFrame#gsec{border:2px solid %s}" % GOLD)
        hh = QHBoxLayout(); self.ext_chip = chip("…"); hh.addWidget(self.ext_chip); hh.addStretch(); v.addLayout(hh)
        self.addr_l = QLabel(""); self.addr_l.setTextFormat(Qt.RichText); self.addr_l.setStyleSheet("font-size:15px"); v.addWidget(self.addr_l)
        bb = QGridLayout(); bb.setSpacing(8); _bbw = []
        _bbw.append(icon_btn("⚡ تفعيل وحماية بضغطة واحدة", self.one_click, "power", "", "يفتح الوصول الخارجي ويطبّق كل طبقات الحماية ويسجّل كل خطوة", perm="automation", primary=True))
        b2 = icon_btn("⏻ إغلاق الوصول الخارجي الآن", self.close_now, "ban", "", "يغلق البورت على الراوتر وجدار ويندوز فوراً", perm="automation")
        b2.setStyleSheet("QPushButton{background:#C0362C;color:#fff;border-radius:12px;padding:8px 14px;font-weight:800}"); _bbw.append(b2)
        _bbw.append(icon_btn("📡 فحص من الإنترنت", self.test_reach, "refresh", "", "")); _bbw.append(icon_btn("🔗 ربط جوال", lambda: self.win.open("emplink") if self.win else None, "phone", "", ""))
        for i, b_ in enumerate(_bbw):
            bb.addWidget(b_, i // 2, i % 2)
        v.addLayout(bb)
        self.oc_res = QLabel(""); self.oc_res.setWordWrap(True); self.oc_res.setTextFormat(Qt.RichText); v.addWidget(self.oc_res)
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
                ar = QLabel("⬅"); ar.setFixedWidth(22); ar.setStyleSheet("color:%s;font-size:18px" % GOLD); fl.addWidget(ar)
        v2.addLayout(fl); bv.addWidget(f2)

        bot = QHBoxLayout(); bot.setSpacing(12); bv.addLayout(bot)
        f3, v3 = glassui.section("⚡ ماذا يفعل زر «تفعيل وحماية بضغطة واحدة»؟", None)
        self.steps_l = []
        for ic, t in (("🚪", "يفتح بورت البرنامج في جدار ويندوز — للبرنامج فقط"), ("🧱", "يغلق من الإنترنت: سطح المكتب البعيد، مشاركة الملفات، SQL"),
                      ("📶", "يحوّل البورت على المايكروتك ويضيف قواعد الحماية (إن فُعّل)"), ("⛔", "يشغّل الحظر التلقائي بعد 3 محاولات خاطئة من نفس العنوان"),
                      ("📝", "يسجّل كل خطوة وسببها في «السجل والحظر»")):
            w, lab = row_item(ic, t); st = chip("—", "#4B5563", "#EEF0F3"); w.layout().addWidget(st); v3.addWidget(w); self.steps_l.append(st)
        bot.addWidget(f3, 1)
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

        f4, v4 = glassui.section("📡 المايكروتك — يُدار من البرنامج", None, "RouterOS 7 · خدمة www-ssl")
        self.mt_chip = chip("غير متصل", "#4B5563", "#EEF0F3"); v4.addWidget(self.mt_chip)
        g = QGridLayout(); g.setHorizontalSpacing(8)
        self.mt_host = QLineEdit(); self.mt_user = QLineEdit(); self.mt_pass = QLineEdit(); self.mt_pass.setEchoMode(QLineEdit.Password)
        self.mt_port = QSpinBox(); self.mt_port.setRange(1, 65535); self.mt_lan = QLineEdit(); self.mt_srv = QLineEdit(); self.mt_ext = QSpinBox(); self.mt_ext.setRange(1024, 65535)
        for w in (self.mt_host, self.mt_user, self.mt_pass, self.mt_lan, self.mt_srv):
            w.setLayoutDirection(Qt.LeftToRight)
        self.mt_pass.setPlaceholderText(T("اتركها فارغة للإبقاء على المحفوظة"))
        for i, (lab, w) in enumerate((("📶 عنوان الراوتر", self.mt_host), ("👤 المستخدم", self.mt_user), ("🔑 كلمة السر", self.mt_pass), ("🔌 بورت REST", self.mt_port),
                                       ("🏢 الشبكة الداخلية", self.mt_lan), ("🖥 عنوان السيرفر", self.mt_srv), ("🌐 البورت الخارجي", self.mt_ext))):
            g.addWidget(QLabel(T(lab)), i // 2, (i % 2) * 2); g.addWidget(w, i // 2, (i % 2) * 2 + 1)
        v4.addLayout(g)
        og = QGridLayout(); self.mt_opts = {}
        for i, (k, t) in enumerate((("nat", "↔ تحويل البورت للسيرفر"), ("black", "⛔ قائمة الحظر aurex_black"), ("trap", "🪤 فخ البورتات الممنوعة"),
                                    ("scan", "📡 كشف فحص البورتات"), ("limit", "🌊 حد الاتصالات لكل عنوان"), ("harden", "🔒 تحصين الراوتر نفسه (بالأوامر اليدوية)"))):
            c = QCheckBox(T(t)); c.setChecked(True); og.addWidget(c, i // 2, i % 2); self.mt_opts[k] = c
        v4.addLayout(og)
        mb = QHBoxLayout()
        mb.addWidget(icon_btn("🔌 اختبار الاتصال", self.mt_test, "refresh", "", "")); mb.addWidget(icon_btn("✓ تطبيق على المايكروتك", self.mt_apply, "check", "", "", perm="automation", primary=True))
        mb.addWidget(icon_btn("📋 نسخ الأوامر يدوياً", self.mt_copy, "list", "", "")); mb.addWidget(icon_btn("🔄 مزامنة الحظر", self.mt_sync, "refresh", "", "")); v4.addLayout(mb)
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
        from .. import mobile
        lan = mobile.lan_ip()
        self.mt_host.setText(r.setting("mt_host", "")); self.mt_user.setText(r.setting("mt_user", "aurex-api") or "aurex-api"); self.mt_port.setValue(int(r.num_setting("mt_port", 443) or 443))
        self.mt_lan.setText(r.setting("mt_lan", "") or ".".join(lan.split(".")[:3]) + ".0/24"); self.mt_srv.setText(r.setting("mt_server", "") or lan)
        self.mt_ext.setValue(int(float(r.setting("ext_port", "48787") or 48787)))
        self.win_t.setRowCount(0) if not self.win_t.rowCount() else None
        if not self.win_t.rowCount():
            put_rows(self.win_t, [("🚪" if a == "allow" else "⛔", ar, port, "—", why) for _, a, port, _, ar, why in SH.win_rules(int(r.num_setting("mobile_port", 8787)))])
        self.tick(); self.fill_log(); self.fill_devs()

    def tick(self):
        if not self.isVisible():
            return
        r = self.repo; sh = self.shield(); stt = sh.stats()
        on = r.setting("ext_on", "0") == "1"
        set_chip(self.ext_chip, "● مفعّل ويعمل من الخارج" if on else "○ داخل الشركة فقط", "ok" if on else "gray")
        lan = "%s:%d" % (__import__("zkdesk.mobile", fromlist=["x"]).lan_ip(), int(r.num_setting("mobile_port", 8787)))
        ext = r.setting("mobile_external", "") or "—"
        self.addr_l.setText("🌐 <b>%s</b> <span style='font-family:Consolas;font-size:16px'>%s</span> &nbsp;<span style='color:%s'>⬅</span>&nbsp; 🖥 <b>%s</b> <span style='font-family:Consolas;font-size:16px'>%s</span>"
                            % (T("عنوان الجوالات"), ext, GOLD, T("السيرفر"), lan))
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

    # ------------------------------------------------------------ تفعيل بضغطة
    def one_click(self):
        if not self.need("automation"):
            return
        r = self.repo
        if r.setting("mobile_enabled", "0") != "1":
            r.set_setting("mobile_enabled", "1")
            if self.win:
                self.win.apply_mobile()
        sh = self.shield(); by = getattr(self.win, "user_name", "") or "المدير"
        mt_on = r.setting("shield_mt", "0") == "1" and r.setting("mt_host", "")
        mode = "manual" if mt_on else (r.setting("ext_mode", "upnp") or "upnp")
        port = int(float(r.setting("ext_port", "48787") or 48787))
        self.oc_res.setText(T("⏳ جارِ التفعيل وتطبيق طبقات الحماية…"))

        def work():
            out = []
            rep = extaccess.enable(r, mode, port, r.setting("ext_ddns", ""), r.secret("ddns_token") or "")
            out.append(("access", rep.get("ok"), "؛ ".join(rep.get("steps", []))[:220]))
            sh.log("access", "", "تفعيل الجوال من خارج الشركة (%s)" % mode, "فُعّل" if rep.get("ok") else "تعذّر", rep.get("address", "") or "؛ ".join(rep.get("steps", []))[:150], by=by)
            res = SH.win_apply(r, int(r.num_setting("mobile_port", 8787)), shield=sh, by=by)
            out.append(("win", all(ok for _, ok, _ in res), "؛ ".join(m for _, ok, m in res if not ok)[:200]))
            if mt_on:
                try:
                    mt = SH.MikroTik.from_repo(r); mres = mt.apply(r.setting("mt_lan", ""), r.setting("mt_server", ""), int(r.num_setting("mobile_port", 8787)), port)
                    ok = all(x[1] for x in mres); out.append(("mt", ok, "" if ok else "؛ ".join(x[2] for x in mres if not x[1])[:200]))
                    sh.log("port", "", "تحويل %s ⬅ %s وقواعد الحماية على المايكروتك" % (port, r.num_setting("mobile_port", 8787)), "فُتح" if ok else "جزئياً", "تفعيل الجوال من الخارج", by=by, where=["المايكروتك"])
                except ValueError as e:
                    out.append(("mt", False, str(e)))
            else:
                out.append(("mt", None, "غير مربوط"))
            r.set_setting("shield_on", "1"); out.append(("ban", True, ""))
            out.append(("log", True, ""))
            return out

        def done(out, err):
            if err:
                self.oc_res.setText(T("تعذّر: ") + str(err)); return
            mapping = {"win": [0, 1], "mt": [2], "ban": [3], "log": [4]}
            for k, ok, msg in out:
                for i in mapping.get(k, []):
                    set_chip(self.steps_l[i], "تم ✓" if ok else ("—" if ok is None else "تعذّر"), "ok" if ok else ("gray" if ok is None else "bad"))
            lines = ["%s %s %s" % ("✅" if ok else ("➖" if ok is None else "❌"), {"access": T("الوصول الخارجي"), "win": T("جدار ويندوز"), "mt": T("المايكروتك"), "ban": T("الحظر التلقائي"), "log": T("السجل")}[k], ("— " + T(msg)) if msg else "")
                     for k, ok, msg in out]
            self.oc_res.setText("<br>".join(lines)); self.log("تفعيل وحماية الجوال الخارجي بضغطة واحدة")
            if self.win:
                self.win.apply_mobile()
            self.refresh()
        run_bg(self, work, done)

    def close_now(self):
        if not self.need("automation") or not ask(self, "إغلاق الوصول للجوالات من خارج الشركة الآن؟\nالجوالات داخل الشركة تبقى تعمل."):
            return
        r = self.repo; sh = self.shield(); by = getattr(self.win, "user_name", "") or "المدير"

        def work():
            extaccess.disable(r); SH.win_close_mobile(r, shield=sh, by=by)
            if r.setting("shield_mt", "0") == "1" and r.setting("mt_host", ""):
                try:
                    mt = SH.MikroTik.from_repo(r)
                    for x in mt._req("GET", "ip/firewall/nat") or []:
                        if str(x.get("comment", "")).startswith("AUREX"):
                            mt._req("DELETE", "ip/firewall/nat/%s" % x[".id"])
                except ValueError:
                    pass
            sh.log("access", "", "إغلاق الوصول الخارجي", "أُغلق", "بقرار المدير — الجوالات داخل الشركة تعمل", by=by)
        run_bg(self, work, lambda *_: (self.oc_res.setText("⏻ " + T("أُغلق الوصول الخارجي. البورت أُغلق على الراوتر وجدار ويندوز.")), self.refresh(),
                                       self.win.apply_mobile() if self.win else None))

    def test_reach(self):
        addr = self.repo.setting("mobile_external", "")
        if not addr:
            return say(self, "فعّل الوصول الخارجي أولاً.", True, "الفحص")
        self.oc_res.setText(T("⏳ جارِ الفحص…"))

        def done(res, err):
            ok, ms = res if res else (False, None)
            self.oc_res.setText(T("✅ وصل خلال %d ms — البورت مفتوح وموجّه للسيرفر") % ms if ok else
                                T("❌ لم يصل. بعض الراوترات لا تسمح بالفحص من داخل الشبكة — جرّب من بيانات الجوال (بدون واي فاي)."))
        run_bg(self, lambda: extaccess.test_reach(addr), done)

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
        self._save_mt()
        self.shield().log("config", "", "تعديل إعدادات جدار الحماية", "حُفظ", "الحظر بعد %d محاولات خلال %d دقيقة" % (self.s_max.value(), self.s_win.value()),
                          by=getattr(self.win, "user_name", "") or "المدير")
        self.log("تعديل إعدادات جدار الحماية"); say(self, "تم الحفظ.", False, "جدار الحماية"); self.refresh()

    def _save_mt(self):
        r = self.repo
        r.set_setting("mt_host", self.mt_host.text().strip()); r.set_setting("mt_user", self.mt_user.text().strip()); r.set_setting("mt_port", self.mt_port.value())
        r.set_setting("mt_lan", self.mt_lan.text().strip()); r.set_setting("mt_server", self.mt_srv.text().strip()); r.set_setting("ext_port", self.mt_ext.value())
        if self.mt_pass.text():
            r.set_secret("mt_pass", self.mt_pass.text()); self.mt_pass.clear()

    def _mt_opts(self):
        return {k: c.isChecked() for k, c in self.mt_opts.items() if k != "harden"}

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
               lambda res, err: put_rows(self.win_t, [("🚪" if "مفتوح" == st else ("⛔" if "مغلق" in st else "⚪"), ar, port, st, why) for ar, port, st, why in (res or [])]) if not err else None)

    def win_remove(self):
        if not self.need("automation") or not ask(self, "إزالة كل قواعد AUREX من جدار ويندوز؟"):
            return
        r = self.repo; sh = self.shield()
        run_bg(self, lambda: SH.win_remove(r, shield=sh), lambda *_: (self.win_msg.setText(T("أُزيلت قواعد AUREX.")), self.win_check()))

    # ------------------------------------------------------------ المايكروتك
    def mt_test(self):
        self._save_mt(); r = self.repo
        self.mt_msg.setText(T("⏳ جارِ الاتصال…"))

        def done(res, err):
            if err:
                set_chip(self.mt_chip, "غير متصل", "bad"); self.mt_msg.setText("❌ " + str(err)); return
            set_chip(self.mt_chip, "🔌 متصل · RouterOS %s" % res["version"], "ok"); self.mt_msg.setText("✅ %s · %s" % (res.get("board", ""), res.get("uptime", "")))
        run_bg(self, lambda: SH.MikroTik.from_repo(r).test(), done)

    def mt_apply(self):
        if not self.need("automation"):
            return
        self._save_mt(); r = self.repo; sh = self.shield(); opts = self._mt_opts(); by = getattr(self.win, "user_name", "") or "المدير"
        self.mt_msg.setText(T("⏳ جارِ التطبيق على المايكروتك…"))

        def work():
            res = SH.MikroTik.from_repo(r).apply(r.setting("mt_lan", ""), r.setting("mt_server", ""), int(r.num_setting("mobile_port", 8787)), int(float(r.setting("ext_port", "48787"))), opts)
            sh.log("port", "", "تطبيق قواعد الحماية على المايكروتك", "طُبّق" if all(x[1] for x in res) else "جزئياً", "؛ ".join(x[0] for x in res if x[1])[:200], by=by, where=["المايكروتك"])
            return res
        run_bg(self, work, lambda res, err: self.mt_msg.setText("❌ " + str(err) if err else "<br>".join("%s %s %s" % ("✅" if ok else "❌", T(w), ("— " + m) if m else "") for w, ok, m in res)))

    def mt_copy(self):
        self._save_mt(); r = self.repo
        txt = SH.mt_script(self.mt_lan.text().strip(), self.mt_srv.text().strip(), int(r.num_setting("mobile_port", 8787)), self.mt_ext.value(), self._mt_opts(), self.mt_opts["harden"].isChecked())
        QGuiApplication.clipboard().setText(txt)
        d = QDialog(self); d.setWindowTitle(T("أوامر المايكروتك")); d.resize(820, 560); vv = QVBoxLayout(d)
        vv.addWidget(QLabel(T("نُسخت للحافظة ✔ — الصقها في Winbox ← New Terminal:")))
        te = QPlainTextEdit(txt); te.setReadOnly(True); te.setLayoutDirection(Qt.LeftToRight); te.setStyleSheet("font-family:Consolas;font-size:12px"); vv.addWidget(te)
        bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(d.reject); vv.addWidget(bb); d.exec()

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
        body = QHBoxLayout(); body.setSpacing(12); self.v.addLayout(body, 1)
        # ---- قائمة الموظفين
        f, v = glassui.section("👥 الموظفون", None)
        self.q = QLineEdit(); self.q.setPlaceholderText(T("🔎 ابحث بالاسم أو الرقم…")); self.q.textChanged.connect(self.fill); v.addWidget(self.q)
        self.flt = QComboBox(); [self.flt.addItem(T(t), k) for k, t in (("all", "الكل"), ("on", "مربوط"), ("no", "بدون جوال"), ("pause", "متوقف"))]; self.flt.currentIndexChanged.connect(self.fill); v.addWidget(self.flt)
        self.lst = QListWidget(); self.lst.setMinimumWidth(300); self.lst.currentItemChanged.connect(self.pick)
        self.lst.setStyleSheet("QListWidget{background:transparent;border:none}QListWidget::item{background:#fff;border:1px solid #E5DFD0;border-radius:12px;padding:8px;margin:3px}"
                               "QListWidget::item:selected{background:%s;border:2px solid %s;color:%s}" % (IVORY, GOLD, NAVY))
        v.addWidget(self.lst, 1); body.addWidget(f, 3)
        # ---- الربط
        c, cv = glassui.section("🔗 ربط الجوال", None)
        c.setStyleSheet(c.styleSheet() + "QFrame#gsec{border:2px solid %s}" % GOLD)
        hh = QHBoxLayout(); self.who = QLabel(T("اختر موظفاً من القائمة")); self.who.setTextFormat(Qt.RichText); self.who.setWordWrap(True); hh.addWidget(self.who, 1)
        self.timer_chip = chip("—", "#9A7212", "#FBF1D6"); hh.addWidget(self.timer_chip); cv.addLayout(hh)
        self.steps = stepper([("اختيار الموظف", "من القائمة"), ("ما يُفتح له", "الخدمات ووقت الدوام"), ("الرمز + الكود", "على جواله الآن"), ("مربوط", "يظهر هنا تلقائياً")]); cv.addWidget(self.steps)
        mode = QHBoxLayout(); mode.addWidget(QLabel(T("طريقة الاتصال المحفوظة في الرمز:"))); self.modes = {}
        for k, t in (("auto", "🔄 تلقائي (الداخلي ثم الخارجي)"), ("lan", "📶 داخل الشركة فقط"), ("ext", "🌐 من الخارج فقط")):
            rb = QRadioButton(T(t)); mode.addWidget(rb); self.modes[k] = rb
        self.modes["auto"].setChecked(True); mode.addStretch(); cv.addLayout(mode)
        gb = QHBoxLayout(); gb.addWidget(icon_btn("🔳 إنشاء الرمز والكود", self.make, "key", "", "", perm="automation", primary=True))
        gb.addWidget(icon_btn("🔄 كود جديد", self.make, "refresh", "", "", perm="automation")); self.hide_b = icon_btn("👁 إخفاء الكود", lambda: self.code.toggle(), "lock", "", ""); gb.addWidget(self.hide_b)
        gb.addWidget(icon_btn("🖨 حفظ الرمز فقط (صورة)", self.save_qr, "print", "", "")); gb.addStretch(); cv.addLayout(gb)
        qrw = QHBoxLayout(); qrw.setSpacing(18)
        qcol = QVBoxLayout(); ql = chip("① امسح بتطبيق الموظف", "#2F5FA8", "#E4EEFB"); qcol.addWidget(ql, 0, Qt.AlignCenter)
        self.qr = QLabel(); self.qr.setFixedSize(220, 220); self.qr.setAlignment(Qt.AlignCenter); self.qr.setStyleSheet("background:#fff;border:2px solid %s;border-radius:18px" % GOLD2); qcol.addWidget(self.qr)
        qrw.addLayout(qcol)
        ccol = QVBoxLayout(); ccol.addWidget(chip("② كود التحقق (8 أحرف) — أعطه للموظف شفهياً", "#9A7212", "#FBF1D6"), 0, Qt.AlignCenter)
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
        self.tm = QTimer(self); self.tm.timeout.connect(self.tick); self.tm.start(1000)

    def refresh(self):
        self.fill(); self.tick()

    def _status(self):
        devs = self.state().emp_devices(); by = {}
        for did, d in devs.items():
            if d.get("active"):
                by.setdefault(d.get("emp_id"), []).append((did, d))
        return by

    def fill(self):
        by = self._status(); k = self.flt.currentData(); q = self.q.text().strip().lower()
        cur = self.eid; self.lst.blockSignals(True); self.lst.clear(); on = no = pause = 0
        for e in self.repo.employees():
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
        put_rows(self.mydevs, [(d["name"], d.get("dev") or "—", d.get("last_seen") or "—", "⏸ متوقف" if d.get("paused") else "🟢") for did, d in ds], [did for did, _ in ds])

    def _mode(self):
        return next(k for k, rb in self.modes.items() if rb.isChecked())

    def make(self):
        if not self.need("automation"):
            return
        s = self.ready()
        if not s:
            return
        if self.eid is None:
            return say(self, "اختر موظفاً أولاً.", True, "ربط جوال الموظف")
        mode = self._mode()
        if mode == "ext" and self.repo.setting("mobile_public", "0") != "1":
            return say(self, "الوصول الخارجي مغلق — فعّله من «جدار الحماية» ← «تفعيل وحماية بضغطة واحدة».", True, "ربط جوال الموظف")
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
        self.shield().log("link", "", "إنشاء رمز + كود ربط لجوال %s" % e["name_ar"], "أُنشئ", "صالح 10 دقائق لمرة واحدة (%s)" % {"auto": "تلقائي", "lan": "داخلي", "ext": "خارجي"}[mode],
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


# ================================================================== ربط جوال المدير
class MgrLinkPage(_Base):
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "ربط جوال المدير", "تطبيق المدير — من خارج النظام بأعلى درجة حماية")
        self.win = win; self._head.hide(); self.v.setSpacing(10); self.exp = 0
        self.v.addWidget(glassui.banner("🛡 ربط جوال المدير — من خارج النظام", "جوال المدير يرى الرواتب والموظفين والسيرفر، لذلك ربطه بأربع طبقات: الرمز + كود 8 أحرف + كلمة سر حساب المدير + موافقة المالك", "shield"))
        body = QHBoxLayout(); body.setSpacing(12); self.v.addLayout(body, 1)
        c, cv = glassui.section("🔗 ربط جوال لمستخدم", None)
        c.setStyleSheet(c.styleSheet() + "QFrame#gsec{border:2px solid %s}" % NAVY)
        uh = QHBoxLayout(); uh.addWidget(QLabel(T("👤 حساب المستخدم:"))); self.user = QComboBox(); self.user.currentIndexChanged.connect(self._user_info); uh.addWidget(self.user, 1)
        self.role_chip = chip("—", GOLD2, NAVY); uh.addWidget(self.role_chip); self.timer_chip = chip("—", "#9A7212", "#FBF1D6"); uh.addWidget(self.timer_chip); cv.addLayout(uh)
        self.steps = stepper([("الرمز", "يمسحه بتطبيق المدير"), ("كود 8 أحرف", "صالح 3 دقائق"), ("كلمة سر الحساب", "على الجوال"), ("موافقة المالك", "هنا")]); cv.addWidget(self.steps)
        mode = QHBoxLayout(); self.modes = {}
        for k, t in (("auto", "🔄 تلقائي"), ("lan", "📶 داخل الشركة"), ("ext", "🌐 من الخارج")):
            rb = QRadioButton(T(t)); mode.addWidget(rb); self.modes[k] = rb
        self.modes["auto"].setChecked(True); mode.addStretch()
        mode.addWidget(icon_btn("🔳 إنشاء الرمز والكود", self.make, "key", "", "", perm="automation", primary=True)); mode.addWidget(icon_btn("👁 إخفاء الكود", lambda: self.code.toggle(), "lock", "", "")); cv.addLayout(mode)
        qrw = QHBoxLayout(); qrw.setSpacing(18)
        qcol = QVBoxLayout(); qcol.addWidget(chip("① امسح بتطبيق المدير", GOLD2, NAVY), 0, Qt.AlignCenter)
        self.qr = QLabel(); self.qr.setFixedSize(220, 220); self.qr.setAlignment(Qt.AlignCenter); self.qr.setStyleSheet("background:#fff;border:2px solid %s;border-radius:18px" % NAVY); qcol.addWidget(self.qr); qrw.addLayout(qcol)
        ccol = QVBoxLayout(); ccol.addWidget(chip("② كود التحقق — للمدير فقط", "#9A7212", "#FBF1D6"), 0, Qt.AlignCenter)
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
        self.tm = QTimer(self); self.tm.timeout.connect(self.tick); self.tm.start(1000)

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
        self.tick()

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
            return say(self, "الوصول الخارجي مغلق — فعّله من «جدار الحماية».", True, "ربط جوال المدير")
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
        put_rows(self.pend, [("📱 " + p["name"], p.get("user_name") or p.get("user") or "—", p["ip"], p.get("dev", "")) for p in pend], [p["pair_id"] for p in pend])
        if pend:
            self.steps.set(4); [set_chip(self.layer[i], "✓", "ok") for i in range(3)]; set_chip(self.layer[3], "بانتظارك", "warn")
        devs = st.devices(); rows, ids = [], []
        for did, d in devs.items():
            if d.get("active"):
                rows.append(("📱 " + d["name"], d.get("user_name") or d.get("user") or "—", d.get("how", "QR + كود"), d.get("last_seen") or "—")); ids.append(did)
        cur = sel_data(self.devs); put_rows(self.devs, rows, ids)
        if cur in ids:
            self.devs.selectRow(ids.index(cur))

    def decide(self, ok, ban=False):
        s = self.srv(); pid = sel_data(self.pend)
        if not (s and pid):
            return say(self, "اختر طلباً من القائمة.", False)
        p = s.state.pending.get(pid, {})
        s.state.decide(pid, ok)
        by = getattr(self.win, "user_name", "") or "المالك"
        if ok:
            did = next((k for k, d in s.state.devices().items() if d.get("active") and d.get("ip") == p.get("ip") and d.get("name") == p.get("name")), None)
            if did:
                s.state.set_perms(did, [k for k, c in self.perm.items() if c.isChecked()])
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
            say(self, "كود استرجاع كلمة سر التطبيق (صالح 10 دقائق، لمرة واحدة):\n\n        %s  %s\n\nأعطه لصاحب الجوال فقط بعد التأكد من هويته." % (code[:3], code[3:]), False, "كود الاسترجاع")

    def unlink(self):
        did = sel_data(self.devs); st = self.state(); d = st.devices().get(did)
        if d and ask(self, "فصل جوال %s؟" % d["name"]):
            st.revoke(did); st.shield.log("link", d.get("ip", ""), "فصل جوال مدير %s" % d["name"], "فُصل", "بقرار المالك", by=getattr(self.win, "user_name", "") or "المالك"); self.tick()
