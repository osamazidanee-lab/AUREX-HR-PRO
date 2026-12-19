"""100.42.0 — الأجهزة والربط ← الكاميرات (مدير النظام بس): ربط كاميرات الأقسام وفحصها وتشغيلها/إطفاؤها.

يمين: الكاميرات المربوطة (الحالة، القسم، تشغيل/إيقاف، تعديل/حذف) + «ربط كاميرا جديدة». يسار: نموذج الربط (الماركة بتعبّي
الرابط والمنفذ ومسار الصورة، وكله بيتعدّل)، و«فحص الاتصال» بيجيب صورة وحدة بالخلفية مع الموديل إذا الماركة بتعطيه.
كلمة السر بتنحفظ مشفّرة وما بترجع تبيّن. فوق: المفتاح العام «الكاميرات مفعّلة». ما في جداول هون (ولا تصدير)."""
import os
import time

from PySide6.QtCore import QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPainterPath, QPixmap
from PySide6.QtWidgets import (QComboBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QSizePolicy, QSpinBox, QVBoxLayout, QWidget)

from .. import cameras as C
from ..i18n import T
from . import design2, theme, uikit
from .pages import Page, run_bg, say

GOLD, NAVY = "#C9973A", "#0B1736"
_FOUND = None                                          # (وقت، نتائج) آخر بحث بالشبكة — 5 دقايق
AUTO_SCAN = True                                       # بحث تلقائي أول ما تنفتح الصفحة (الاختبارات بتطفيه: AUREX_NO_CAMSCAN=1)


def _thumb(img=None, w=120, h=72):
    """صورة مصغّرة (من الفحص، بالذاكرة) أو مستطيل كحلي فيه أيقونة كاميرا."""
    dpr = 2; pm = QPixmap(w * dpr, h * dpr); pm.setDevicePixelRatio(dpr); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
    path = QPainterPath(); path.addRoundedRect(QRectF(0, 0, w, h), 10, 10); p.setClipPath(path)
    if img is not None and not img.isNull():
        p.drawImage(QRectF(0, 0, w, h), img.scaled(w * dpr, h * dpr, Qt.KeepAspectRatioByExpanding, Qt.SmoothTransformation))
    else:
        p.fillRect(QRectF(0, 0, w, h), QColor("#1E293B")); p.fillRect(QRectF(0, h * .55, w, h * .45), QColor("#111827"))
        ic = design2.pix("camera", h * .4, "#64748B"); s = h * .4
        p.drawPixmap(QRectF((w - s) / 2, (h - s) / 2, s, s), ic, QRectF(0, 0, ic.width(), ic.height()))
    p.end()
    return pm


def _chip(text, fg, bg):
    l = QLabel(text); l.setAlignment(Qt.AlignCenter)
    l.setStyleSheet("color:%s;background:%s;border-radius:10px;padding:3px 10px;font-weight:800;font-size:12px" % (fg, bg))
    return l


class CamCard(QFrame):
    """بطاقة كاميرا بالقائمة."""
    def __init__(self, page, cam, dept_name, online):
        super().__init__(); self.cam = cam; self.setObjectName("camcard")
        self.setStyleSheet("QFrame#camcard{background:#FFFFFF;border:1px solid #E6ECFA;border-radius:16px}QFrame#camcard QLabel{background:transparent}")
        h = QHBoxLayout(self); h.setContentsMargins(12, 10, 12, 10); h.setSpacing(10)
        th = QLabel(); th.setPixmap(_thumb(page.thumbs.get(cam["id"]), 96, 60)); th.setFixedSize(96, 60); h.addWidget(th)
        tv = QVBoxLayout(); tv.setSpacing(2)
        n = QLabel(cam["name"]); n.setStyleSheet("font-size:15px;font-weight:900;color:#0B1B3F")
        sub = QLabel("%s · %s %d · %s" % (cam["ip"], T("قناة"), int(cam.get("channel") or 1), C.BRAND_LABELS.get(cam["brand"], "")))
        sub.setStyleSheet("font-size:12px;color:#64748B"); sub.setLayoutDirection(Qt.LeftToRight) if False else None
        for lb in (n, sub):                                            # 100.43.0: أسماء الماركات الطويلة ما توسّع الصفحة
            lb.setToolTip(lb.text()); lb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); lb.setMinimumWidth(60)
        tv.addWidget(n); tv.addWidget(sub); h.addLayout(tv, 1)
        chips = QVBoxLayout(); chips.setSpacing(4)
        chips.addWidget(_chip(dept_name or T("بلا قسم"), "#3730A3", "#EEF2FF"))
        if not cam["enabled"]:
            chips.addWidget(_chip(T("مطفية"), "#475569", "#F1F5F9"))
        elif online is None:
            chips.addWidget(_chip(T("قيد الفحص"), "#475569", "#F1F5F9"))
        else:
            chips.addWidget(_chip(T("متصلة") if online else T("مقطوعة"), "#166534" if online else "#B91C1C", "#DCFCE7" if online else "#FEE2E2"))
        h.addLayout(chips)
        from .empui import Toggle
        tg = Toggle("", "#16A34A", flat=True); tg.setChecked(bool(cam["enabled"])); tg.setFixedWidth(52); tg.setToolTip(T("فتح/إطفاء الكاميرا داخل البرنامج"))
        tg.toggled.connect(lambda on, cid=cam["id"]: page.toggle_cam(cid, on)); h.addWidget(tg); self.toggle = tg
        bv = QVBoxLayout(); bv.setSpacing(4)
        for ic, tip, fn in (("edit", "تعديل", lambda: page.edit(cam["id"])), ("x", "حذف", lambda: page.remove(cam["id"]))):
            b = QPushButton(); b.setIcon(theme.soft("edit" if ic == "edit" else "trash", 26)); b.setIconSize(QSize(26, 26)); b.setFixedSize(34, 30)
            b.setToolTip(T(tip)); b.setCursor(Qt.PointingHandCursor); b.setStyleSheet("QPushButton{border:none;background:transparent}")
            b.clicked.connect(fn); bv.addWidget(b)
        h.addLayout(bv)


class FoundRow(QFrame):
    """100.43.0: كاميرا لقيناها على الشبكة (لسا مش مربوطة)."""
    def __init__(self, page, f, linked):
        super().__init__(); self.setObjectName("camfound")
        self.setStyleSheet("QFrame#camfound{background:#FFFDF5;border:1px solid #F3E3B5;border-radius:12px}QFrame#camfound QLabel{background:transparent}")
        h = QHBoxLayout(self); h.setContentsMargins(10, 6, 10, 6); h.setSpacing(8)
        ic = QLabel(); ic.setPixmap(design2.pix("camera", 22, GOLD)); ic.setFixedSize(26, 26); h.addWidget(ic)
        tv = QVBoxLayout(); tv.setSpacing(0)
        t = QLabel("\u2066%s\u2069  ·  %s" % (f["ip"], C.BRAND_LABELS.get(f.get("brand"), f.get("brand") or "")))
        t.setStyleSheet("font-size:13px;font-weight:900;color:#0B1B3F")
        det = [x for x in (f.get("model") or f.get("name"), "ONVIF" if f.get("onvif") else "",
                           (T("منافذ") + " \u2066" + ", ".join(str(p) for p in f.get("ports") or []) + "\u2069") if f.get("ports") else "") if x]
        sub = QLabel(" · ".join(det)); sub.setStyleSheet("font-size:11px;color:#64748B")
        for lb in (t, sub):                                               # نص طويل ما بيوسّع الصفحة
            lb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred); lb.setMinimumWidth(40)
        tv.addWidget(t); tv.addWidget(sub); h.addLayout(tv, 1)
        if linked:
            h.addWidget(_chip(T("مربوطة"), "#166534", "#DCFCE7"))
        else:
            b = QPushButton(T("ربط")); b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet("QPushButton{color:%s;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #F3D98B,stop:1 #D6A93E);border:none;"
                            "border-radius:10px;padding:5px 16px;font-weight:900}" % NAVY)
            b.clicked.connect(lambda: page.use_found(f)); h.addWidget(b)


class CamerasPage(Page):
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "كاميرات الأقسام", "بث مباشر داخل البرنامج دون تسجيل أو حفظ، ويربط مدير النظام وحده الكاميرات")
        self.win = win; self.user = (getattr(win, "user", None) or {}); self.cams = []; self.depts = []; self.status = {}; self.thumbs = {}
        self.edit_id = None; self._busy = False; self._grab = None
        if not C.is_admin(self.user):                                   # الصفحة نفسها بترفض (مش بس القائمة)
            lb = QLabel(T("إدارة الكاميرات لمدير النظام فقط")); lb.setObjectName("hint"); self.v.addWidget(lb); self.v.addStretch(); return
        from .empui import Toggle
        top = QHBoxLayout(); top.setSpacing(10)
        self.on_tg = Toggle(T("الكاميرات مفعّلة"), "#16A34A"); self.on_tg.setMinimumWidth(190); self.on_tg.setChecked(C.enabled(repo))
        self.on_tg.toggled.connect(self.set_global); top.addWidget(self.on_tg)
        note = QLabel(T("غير مفعّلة = لا يطّلع أحد على أي كاميرا، ولا تظهر أزرار «مباشر» في «المداومون الآن»."))
        note.setObjectName("hint"); note.setWordWrap(True); top.addWidget(note, 1); self.v.addLayout(top)
        body = QHBoxLayout(); body.setSpacing(14); self.v.addLayout(body, 1)
        # ---- القائمة
        self.lp = uikit.panel(T("الكاميرات المربوطة"))
        self.count = _chip("0", "#3730A3", "#EEF2FF"); self.lp.head.insertWidget(1, self.count)
        self.listw = QWidget(); self.lv = QVBoxLayout(self.listw); self.lv.setContentsMargins(0, 0, 0, 0); self.lv.setSpacing(8)
        self.lp.body.addWidget(self.listw)
        add = QPushButton("+  " + T("ربط كاميرا جديدة")); add.setCursor(Qt.PointingHandCursor); add.setMinimumHeight(48)
        add.setStyleSheet("QPushButton{color:#8A6A1E;background:#FFFBEB;border:1.5px dashed #D6A93E;border-radius:14px;font-size:15px;font-weight:900}"
                          "QPushButton:hover{background:#FEF3C7}")
        add.clicked.connect(self.new); self.lp.body.addWidget(add)
        who = QLabel(T("من يطّلع على الكاميرا: مدير النظام، والمستخدمون الممنوحون صلاحية «مشاهدة كاميرات الأقسام» ضمن حدود أقسامهم فقط."))
        who.setObjectName("hint"); who.setWordWrap(True); self.lp.body.addWidget(who); self.lp.body.addStretch()
        # ---- 100.43.0: كاميرات الشبكة (اكتشاف تلقائي بلا كلمة سر)
        self.dp = uikit.panel(T("كاميرات الشبكة"))
        self.found_n = _chip("…", "#8A6A1E", "#FFFBEB"); self.dp.head.insertWidget(1, self.found_n)
        self.b_scan = QPushButton(T("بحث من جديد")); self.b_scan.setCursor(Qt.PointingHandCursor)
        self.b_scan.setStyleSheet("QPushButton{color:#8A6A1E;background:#FFFBEB;border:1px solid #F3D98B;border-radius:10px;padding:4px 12px;font-weight:800}")
        self.b_scan.clicked.connect(lambda: self.discover(True)); self.dp.head.addWidget(self.b_scan)
        self.fw = QWidget(); self.fv = QVBoxLayout(self.fw); self.fv.setContentsMargins(0, 0, 0, 0); self.fv.setSpacing(6)
        self.dp.body.addWidget(self.fw)
        fh = QLabel(T("يبحث عن كاميرات ONVIF وأي جهاز يفتح منفذ بث على شبكة هذا الجهاز نفسها، دون اسم مستخدم أو كلمة سر. اضغط «ربط» فتُملأ الماركة والعنوان والمنافذ تلقائياً."))
        fh.setObjectName("hint"); fh.setWordWrap(True); self.dp.body.addWidget(fh)
        col = QWidget(); cv = QVBoxLayout(col); cv.setContentsMargins(0, 0, 0, 0); cv.setSpacing(14)
        cv.addWidget(self.dp); cv.addWidget(self.lp, 1)
        body.addWidget(col, 5)
        # ---- النموذج
        fp = self.fp = uikit.panel(T("ربط كاميرا")); body.addWidget(fp, 6)
        g = QGridLayout(); g.setHorizontalSpacing(12); g.setVerticalSpacing(4); fp.body.addLayout(g)
        lab = lambda t: (lambda l: (l.setStyleSheet("font-weight:800;color:#475569;font-size:12px"), l)[1])(QLabel(T(t)))
        self.f_name = QLineEdit(); self.f_dept = QComboBox(); self.f_brand = QComboBox()
        for k, t in C.BRAND_LABELS.items():
            self.f_brand.addItem(T(t), k)
        for cb in (self.f_brand, self.f_dept):                         # 100.43.0: أسماء الماركات طويلة — ما توسّع الصفحة
            cb.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); cb.setMinimumContentsLength(12)
        self.f_path = QComboBox(); self.f_path.setSizeAdjustPolicy(QComboBox.AdjustToMinimumContentsLengthWithIcon); self.f_path.setMinimumContentsLength(12); self.f_ip = QLineEdit(); self.f_ip.setPlaceholderText("192.168.1.64")
        self.f_rtsp = QSpinBox(); self.f_http = QSpinBox()
        for sp in (self.f_rtsp, self.f_http):
            sp.setRange(1, 65535)
        self.f_user = QLineEdit(); self.f_pw = QLineEdit(); self.f_pw.setEchoMode(QLineEdit.Password)
        self.f_ch = QSpinBox(); self.f_ch.setRange(1, 512)
        for w in (self.f_ip, self.f_user, self.f_pw):
            w.setLayoutDirection(Qt.LeftToRight)
        qrow, self.f_q = uikit.seg_row([("sub", T("خفيفة")), ("main", T("عالية"))], "sub", lambda k: None, self)
        rows = [(("اسم الكاميرا", self.f_name), ("القسم", self.f_dept)),
                (("الماركة", self.f_brand), ("شكل المسار", self.f_path)),
                (("عنوان IP", self.f_ip), ("رقم القناة (لو جهاز NVR)", self.f_ch)),
                (("منفذ البث (RTSP)", self.f_rtsp), ("منفذ HTTP (للصورة)", self.f_http)),
                (("اسم المستخدم", self.f_user), ("كلمة المرور", self.f_pw))]
        r = 0
        for (t1, w1), (t2, w2) in rows:
            g.addWidget(lab(t1), r, 0); g.addWidget(lab(t2), r, 1); g.addWidget(w1, r + 1, 0); g.addWidget(w2, r + 1, 1); r += 2
        g.addWidget(lab("جودة البث"), r, 0); qw = QWidget(); qw.setLayout(qrow); g.addWidget(qw, r + 1, 0)
        self.f_en = Toggle(T("مفعّلة داخل البرنامج"), "#16A34A"); g.addWidget(self.f_en, r + 1, 1); r += 2
        g.setColumnStretch(0, 1); g.setColumnStretch(1, 1)
        # متقدّم: الرابط ومسار الصورة
        self.adv_btn = QPushButton(T("متقدّم: رابط البث ومسار الصورة") + "  ▾"); self.adv_btn.setCheckable(True); self.adv_btn.setCursor(Qt.PointingHandCursor)
        self.adv_btn.setStyleSheet("QPushButton{border:none;background:transparent;color:#8A6A1E;font-weight:800;text-align:right}")
        fp.body.addWidget(self.adv_btn)
        self.adv = QWidget(); av = QGridLayout(self.adv); av.setContentsMargins(0, 0, 0, 0); av.setHorizontalSpacing(12); av.setVerticalSpacing(4)
        self.f_tpl = QLineEdit(); self.f_snap = QLineEdit()
        for w in (self.f_tpl, self.f_snap):
            w.setLayoutDirection(Qt.LeftToRight)
        self.f_tpl.setToolTip(T("يقبل {ip} {port} {ch} {s}، و{s} = رمز الجودة حسب الماركة"))
        av.addWidget(lab("رابط البث RTSP"), 0, 0); av.addWidget(self.f_tpl, 1, 0); av.addWidget(lab("مسار الصورة (snapshot) عبر HTTP"), 0, 1); av.addWidget(self.f_snap, 1, 1)
        self.url_hint = QLabel(""); self.url_hint.setObjectName("hint"); self.url_hint.setWordWrap(True); av.addWidget(self.url_hint, 2, 0, 1, 2)
        av.setColumnStretch(0, 3); av.setColumnStretch(1, 2)
        fp.body.addWidget(self.adv); self.adv.hide(); self.adv_btn.toggled.connect(self.adv.setVisible)
        # نتيجة الفحص
        self.res = QFrame(); self.res.setObjectName("camres"); rh = QHBoxLayout(self.res); rh.setContentsMargins(12, 10, 12, 10); rh.setSpacing(12)
        rv = QVBoxLayout(); rv.setSpacing(2); self.res_t = QLabel(""); self.res_d = QLabel(""); self.res_d.setWordWrap(True)
        rv.addWidget(self.res_t); rv.addWidget(self.res_d); rh.addLayout(rv, 1)
        self.res_img = QLabel(); self.res_img.setFixedSize(176, 99); rh.addWidget(self.res_img)
        fp.body.addWidget(self.res); self.res.hide()
        bh = QHBoxLayout(); bh.setSpacing(8)
        self.b_save = QPushButton(T("حفظ")); self.b_save.setObjectName("savebtn"); self.b_save.clicked.connect(self.save)
        self.b_test = QPushButton(T("فحص الاتصال")); self.b_test.clicked.connect(self.test)
        self.b_cancel = QPushButton(T("إلغاء")); self.b_cancel.clicked.connect(self.new)
        for b in (self.b_save, self.b_test, self.b_cancel):
            b.setMinimumHeight(40); b.setCursor(Qt.PointingHandCursor); bh.addWidget(b)
        bh.addStretch(); fp.body.addLayout(bh); fp.body.addStretch()
        self.f_brand.currentIndexChanged.connect(self._brand_changed); self.f_path.currentIndexChanged.connect(self._path_changed)
        for w in (self.f_ip, self.f_tpl, self.f_snap, self.f_user):
            w.textChanged.connect(self._preview)
        for w in (self.f_ch, self.f_rtsp, self.f_http):
            w.valueChanged.connect(self._preview)
        self._timer = theme.vis_timer(self, 60000, self.refresh)
        self.found = []; self._scanning = False; self._searched = False
        self.new(); self.refresh()
        if AUTO_SCAN and os.environ.get("AUREX_NO_CAMSCAN") != "1":
            QTimer.singleShot(300, lambda: self.discover(False))

    # ---------------------------------------------------------- البيانات
    def _load(self):
        cams = C.list_all(self.repo, self.user); depts = self.repo.departments()
        return cams, depts, C.probe([c for c in cams if c["enabled"]])

    def refresh(self):
        if self._busy or not C.is_admin(self.user):
            return
        self._busy = True

        def done(res, err):
            self._busy = False
            if err or res is None:
                return
            self.cams, self.depts, self.status = res
            self._fill_depts(); self._paint_list(); self._paint_found()
        run_bg(self, self._load, done)

    def _fill_depts(self):
        cur = self.f_dept.currentData(); self.f_dept.blockSignals(True); self.f_dept.clear(); self.f_dept.addItem(T("بلا قسم"), None)
        for d in self.depts:
            self.f_dept.addItem(d["name_ar"], d["id"])
        i = self.f_dept.findData(cur); self.f_dept.setCurrentIndex(max(0, i)); self.f_dept.blockSignals(False)

    def _paint_list(self):
        while self.lv.count():
            it = self.lv.takeAt(0)
            wd = it.widget()
            if wd is not None:                                  # 100.53.0: إخفاء فوري (كان القديم يضل ظاهر تحت الجديد فيتراكب النص)
                wd.hide(); wd.deleteLater()
        names = {d["id"]: d["name_ar"] for d in self.depts}
        for c in self.cams:
            self.lv.addWidget(CamCard(self, c, names.get(c["dept_id"], ""), self.status.get(c["id"]) if c["enabled"] else None))
        if not self.cams:
            e = QLabel(T("لا توجد كاميرات بعد: اربط أول كاميرا من الزر بالأسفل.")); e.setObjectName("hint"); self.lv.addWidget(e)
        self.count.setText(str(len(self.cams)))
        try:
            theme.restyle_tree(self.listw)
        except Exception:
            pass

    # ---------------------------------------------------------- النموذج
    def _brand_changed(self, *_):
        k = self.f_brand.currentData() or "generic"; b = C.BRANDS[k]
        self.f_path.blockSignals(True); self.f_path.clear()
        for pk in b["paths"]:
            self.f_path.addItem(T(C.PATH_LABELS.get(pk, pk)), pk)
        self.f_path.setCurrentIndex(max(0, self.f_path.findData(b["path"]))); self.f_path.blockSignals(False)
        self.f_path.setEnabled(len(b["paths"]) > 1)
        if not getattr(self, "_loading", False):
            self.f_rtsp.setValue(b["rtsp_port"]); self.f_http.setValue(b["http_port"])
            self.f_tpl.setText(C.default_tpl(k)); self.f_snap.setText(b["snap"])
        if k == "generic":
            self.adv_btn.setChecked(True)
        self._preview()

    def _path_changed(self, *_):
        if not getattr(self, "_loading", False):
            self.f_tpl.setText(C.default_tpl(self.f_brand.currentData(), self.f_path.currentData()))
        self._preview()

    def _data(self):
        q = next((k for k, b in self.f_q.items() if b.isChecked()), "sub")
        return {"id": self.edit_id, "name": self.f_name.text(), "dept_id": self.f_dept.currentData(), "brand": self.f_brand.currentData(),
                "path": self.f_path.currentData(), "ip": self.f_ip.text(), "rtsp_port": self.f_rtsp.value(), "http_port": self.f_http.value(),
                "username": self.f_user.text(), "channel": self.f_ch.value(), "quality": q, "enabled": self.f_en.isChecked(),
                "rtsp_tpl": self.f_tpl.text().strip(), "snap_path": self.f_snap.text().strip()}

    def _preview(self, *_):
        d = self._data()
        try:
            note = {"provision": "تختلف صيغ Provision-ISR حسب الطراز، جرّب شكل المسار الآخر أو اكتب الرابط يدوياً.",
                    "onvif": "كاميرا ONVIF: اعمل «فحص الاتصال» أول لحتى نجيب رابط البث من الكاميرا"}.get(d.get("brand"), "")
            self.url_hint.setText(T("الرابط (خفيفة):") + " " + (C.rtsp_url(d, "sub") or "—") + "   ·   " + T("الصورة:") + " " + (C.snapshot_url(d) or "—")
                                  + (("\n" + T(note)) if note else ""))
        except Exception:
            self.url_hint.setText("")

    def _forget_test(self):
        """100.43.0: نتيجة فحص قديمة ما بتنحفظ على كاميرا تانية (الموديل والصورة المصغّرة)."""
        self._test_img = None; self._model = ""; self._test_sig = None

    def _sig(self, d=None):
        d = d or self._data()
        return (self.edit_id, str(d.get("ip") or "").strip(), d.get("brand"), int(d.get("channel") or 1))

    def new(self):
        self.edit_id = None; self._loading = False; self._forget_test()
        self.fp.title.setText(T("ربط كاميرا جديدة"))
        for w in (self.f_name, self.f_ip, self.f_user, self.f_pw):
            w.clear()
        self.f_pw.setPlaceholderText(""); self.f_ch.setValue(1); self.f_dept.setCurrentIndex(0); self.f_en.setChecked(True)
        self.f_q["sub"].setChecked(True)
        self.f_brand.setCurrentIndex(0); self._brand_changed(); self.res.hide()

    def edit(self, cid):
        c = next((x for x in self.cams if x["id"] == cid), None)
        if c is None:
            return
        self.edit_id = cid; self._loading = True; self._forget_test()
        try:
            self.fp.title.setText(T("تعديل كاميرا") + " — " + c["name"])
            self.f_name.setText(c["name"]); self.f_ip.setText(c["ip"]); self.f_user.setText(c.get("username") or "")
            self.f_pw.clear(); self.f_pw.setPlaceholderText(T("محفوظة ومشفّرة: اتركها فاضية لتضل نفسها") if c.get("has_pass") else "")
            self.f_brand.setCurrentIndex(max(0, self.f_brand.findData(c["brand"]))); self._brand_changed()
            self.f_path.setCurrentIndex(max(0, self.f_path.findData(c.get("path"))))
            self.f_rtsp.setValue(int(c["rtsp_port"] or 554)); self.f_http.setValue(int(c["http_port"] or 80)); self.f_ch.setValue(int(c["channel"] or 1))
            self.f_tpl.setText(c.get("rtsp_tpl") or C.default_tpl(c["brand"], c.get("path"))); self.f_snap.setText(c.get("snap_path") or "")
            self.f_dept.setCurrentIndex(max(0, self.f_dept.findData(c["dept_id"])))
            self.f_q.get(c.get("quality") or "sub", self.f_q["sub"]).setChecked(True); self.f_en.setChecked(bool(c["enabled"]))
        finally:
            self._loading = False
        self.res.hide(); self._preview()

    def save(self):
        d = self._data(); pw = self.f_pw.text()
        try:
            cid = C.save(self.repo, self.user, d, pw if (pw or not self.edit_id) else None)
        except (ValueError, C.CameraDenied) as e:
            return say(self, T(str(e)), True, T("الكاميرات"))
        fresh = getattr(self, "_test_sig", None) == self._sig(d)          # الفحص كان لنفس الكاميرا ونفس العنوان
        model = getattr(self, "_model", "")
        if fresh and model:
            try:
                C.set_model(self.repo, self.user, cid, model)
            except Exception:
                pass
        if fresh and getattr(self, "_test_img", None) is not None:
            self.thumbs[cid] = self._test_img
        self.f_pw.clear(); self.edit_id = cid; self._test_sig = self._sig(); self.refresh(); self._paint_found()
        say(self, T("انحفظت الكاميرا: كلمة المرور مشفّرة."), False, T("الكاميرات"))

    def toggle_cam(self, cid, on):
        try:
            C.set_cam_enabled(self.repo, self.user, cid, on)
        except C.CameraDenied as e:
            return say(self, T(str(e)), True, T("الكاميرات"))
        QTimer.singleShot(0, self.refresh)

    def remove(self, cid):
        c = next((x for x in self.cams if x["id"] == cid), None)
        if c is None:
            return
        from .pages import ask
        if not ask(self, T("حذف الكاميرا «%s»؟") % c["name"]):
            return
        C.delete(self.repo, self.user, cid); self.thumbs.pop(cid, None)
        if self.edit_id == cid:
            self.new()
        self.refresh()

    def set_global(self, on):
        try:
            C.set_enabled(self.repo, self.user, on)
        except C.CameraDenied as e:
            say(self, T(str(e)), True, T("الكاميرات"))
        w = self.win
        if w is not None and hasattr(w, "_refresh_alerts"):
            QTimer.singleShot(0, lambda: w._refresh_alerts(force=True))

    # ---------------------------------------------------------- فحص الاتصال (بالخلفية، صورة وحدة بالذاكرة)
    def test(self):
        d = self._data(); pw = self.f_pw.text()
        try:
            C._clean(d, testing=True)
        except ValueError as e:
            return say(self, T(str(e)), True, T("الكاميرات"))
        if not pw and self.edit_id:
            old = next((x for x in self.cams if x["id"] == self.edit_id), None) or {}
            if (str(old.get("ip") or "").strip() != str(d["ip"]).strip() or (old.get("username") or "") != (d.get("username") or "")):
                # 100.43.0: كلمة السر المحفوظة ما بتنبعت لعنوان أو مستخدم جديد
                return say(self, T("غيّرت العنوان أو اسم المستخدم، اكتب كلمة المرور من جديد للفحص."), True, T("الكاميرات"))
            try:
                pw = C.secret(self.repo, self.user, self.edit_id)
            except Exception:
                pw = ""
        self._show_res(None, T("جارٍ الفحص…"), "", None); self.b_test.setEnabled(False)
        self._forget_test(); sig = self._sig(d)

        def done(res, err):
            self.b_test.setEnabled(True)
            if err or not res:
                return self._show_res(False, T("تعذّر الفحص"), C.redact(str(err or "")), None)
            if res.get("onvif"):                                      # 100.43.0: الكاميرا عطت روابطها — منعبّيها بالنموذج
                ov = res["onvif"]
                self.f_tpl.setText(ov["rtsp_tpl"]); self.f_snap.setText(ov.get("snap_path") or "")
                self.f_rtsp.setValue(int(ov["rtsp_port"])); self.f_http.setValue(int(ov["http_port"]))
                self.adv_btn.setChecked(True)
                d.update({k: ov[k] for k in ("rtsp_tpl", "rtsp_port", "snap_path", "http_port")})
            img = QImage.fromData(res["image"]) if res.get("image") else None
            self._model = res.get("model") or ""; self._test_sig = sig
            if img is not None and not img.isNull():
                return self._ok(d, img, res, "ONVIF" if res.get("onvif") else "")
            if res.get("auth"):                                       # رفض الدخول: ولا محاولة زيادة عبر RTSP
                return self._show_res(False, T("الاتصال فشل"), T(res.get("error") or C.AUTH_ERR), None)
            if res.get("rtsp"):                                       # ما في صورة HTTP: إطار واحد من البث نفسه ثم نسكّر
                return self._grab_rtsp(d, pw, res)
            self._show_res(False, T("الاتصال فشل"), T(res.get("error") or "") , None)
        run_bg(self, lambda: C.test(d, pw), done)

    def _ok(self, d, img, res, via=""):
        self._test_img = img
        if self.edit_id:
            self.thumbs[self.edit_id] = img
        model = res.get("model") or ""
        det = " · ".join(x for x in (C.BRAND_LABELS.get(d["brand"], "") + ((" " + model) if model else ""),
                                     "%s \u2066%d×%d\u2069" % (T("صورة"), img.width(), img.height()), via, "\u2066%d ms\u2069" % res.get("ms", 0)) if x)
        self._show_res(True, "✓ " + T("الاتصال ناجح"), det + "\n" + T("تُحفظ كلمة المرور مشفّرة · لا يوجد تسجيل"), img)

    def _grab_rtsp(self, d, pw, res):
        from . import camlive
        if not camlive.multimedia_ok():
            return self._show_res(True, "✓ " + T("منفذ البث مفتوح"), T("لا يوجد مسار صورة: تظهر الصورة في البث المباشر."), None)
        self._show_res(None, T("المنفذ مفتوح: عم نجيب إطار من البث…"), "", None)
        src = self._grab = camlive.RtspSource(C.rtsp_url(d, "sub", pw), self)

        def got(img):
            if self._grab is src:
                self._grab = None; src.stop(); self._ok(d, img, res, "RTSP")

        def bad(why):
            if self._grab is src:
                self._grab = None; src.stop()
                if C.auth_failed(why):
                    C.mark_bad_auth(d, pw)
                    return self._show_res(False, T("الاتصال فشل"), T(C.AUTH_ERR), None)
                self._show_res(True, "✓ " + T("منفذ البث مفتوح"), T("لكن لم تصل صورة من البث خلال 6 ثوانٍ. تأكّد من اسم المستخدم وكلمة المرور والرابط.") + "\n" + C.redact(why), None)
        src.frame.connect(got); src.failed.connect(bad)
        try:
            src.start()
        except Exception as e:
            bad(str(e))

    def _show_res(self, ok, title, detail, img):
        self.res.show()
        bg, bd, fg = (("#F0FDF4", "#86EFAC", "#166534") if ok else ("#FEF2F2", "#FCA5A5", "#B91C1C") if ok is False else ("#F8FAFC", "#E2E8F0", "#475569"))
        self.res.setStyleSheet("QFrame#camres{background:%s;border:1.5px solid %s;border-radius:14px}QFrame#camres QLabel{background:transparent}" % (bg, bd))
        self.res_t.setText(title); self.res_t.setStyleSheet("font-size:16px;font-weight:900;color:%s" % fg)
        self.res_d.setText(detail); self.res_d.setStyleSheet("font-size:12px;color:#475569")
        self.res_img.setPixmap(_thumb(img, 176, 99)); self.res_img.setVisible(img is not None)
        try:
            theme.restyle_tree(self.res)
        except Exception:
            pass

    # ---------------------------------------------------------- 100.43.0: اكتشاف كاميرات الشبكة
    def discover(self, force=False):
        if self._scanning or not C.is_admin(self.user):
            return
        from .. import camfind
        if not force and _FOUND is not None and time.monotonic() - _FOUND[0] < 300:
            self.found = _FOUND[1]; self._searched = True; return self._paint_found()
        self._scanning = True; self.found_n.setText(T("جارٍ البحث…")); self.b_scan.setEnabled(False)

        def done(res, err):
            global _FOUND
            self._scanning = False; self._searched = True; self.b_scan.setEnabled(True)
            self.found = list(res or []) if not err else []
            if not err:
                _FOUND = (time.monotonic(), self.found)
            self._paint_found()
        run_bg(self, lambda: camfind.discover(), done)

    def _paint_found(self):
        if not hasattr(self, "fv"):
            return
        while self.fv.count():
            it = self.fv.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()
        linked = {str(c.get("ip") or "").strip() for c in self.cams}
        for f in self.found[:40]:
            self.fv.addWidget(FoundRow(self, f, f["ip"] in linked))
        if not self.found and not self._scanning and self._searched:
            e = QLabel(T("لم يُعثر على كاميرات في هذه الشبكة. تأكّد أن الكاميرا والجهاز على الشبكة نفسها، أو اربطها يدوياً.")); e.setObjectName("hint")
            e.setWordWrap(True); self.fv.addWidget(e)
        self.found_n.setText(T("جارٍ البحث…") if self._scanning else (str(len(self.found)) if self._searched else "…"))
        try:
            theme.restyle_tree(self.dp)
        except Exception:
            pass

    def use_found(self, f):
        """«ربط» من نتائج البحث: الماركة والعنوان والمنافذ بيتعبّوا لحالهم، وبيضل اسم المستخدم وكلمة السر."""
        self.new()
        self.f_brand.setCurrentIndex(max(0, self.f_brand.findData(f.get("brand") or "onvif"))); self._brand_changed()
        self.f_ip.setText(f["ip"]); self.f_rtsp.setValue(int(f.get("rtsp_port") or 554)); self.f_http.setValue(int(f.get("http_port") or 80))
        self.f_name.setText((f.get("model") or f.get("name") or C.BRAND_LABELS.get(f.get("brand"), "")).strip()[:80] + " · " + f["ip"])
        if self.f_brand.currentData() in ("onvif", "generic"):
            self.adv_btn.setChecked(True)
        self.f_user.setText(self.f_user.text() or "admin"); self.f_pw.setFocus()
        self._preview()

    def hideEvent(self, e):
        if self._grab is not None:
            self._grab.stop(); self._grab = None
        super().hideEvent(e)
