# -*- coding: utf-8 -*-
"""100.21.0 — «مراقبة البورتات والحماية» و«تطبيق الجوال من خارج الشركة» (السيرفر الرئيسي فقط)."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QProgressBar,
                               QRadioButton, QSpinBox, QTableWidgetItem, QVBoxLayout)

from .. import extaccess, netsec, netsys, portmon, svcmode
from ..i18n import T
from .pages import Page, ask, icon_btn, run_bg, say
from .syscenter import _card, _chip
from .netdiag_page import _Kpi, _table

LEVEL_UI = {portmon.HIGH: ("● عالية", "#BE123C", "#FFE4E6"), portmon.MED: ("● متوسطة", "#B45309", "#FEF3C7"),
            portmon.LOW: ("● منخفضة", "#1D4ED8", "#DBEAFE"), portmon.SAFE: ("● آمن", "#047857", "#DCFCE7"), portmon.INFO: ("● معلومة", "#334155", "#F1F5F9")}
OPS = [("keep", "إبقاء"), ("close", "إغلاق"), ("restrict", "تقييد للشبكة المحلية"), ("allow_ip", "السماح لعنوان محدد…"), ("undo", "تراجع (إرجاع كما كان)")]


class _Elevated:
    """تشغيل سكربت بصلاحية مدير ومتابعة تقدّمه."""
    def _elevated(self, script, done):
        if getattr(self, "_busy", False):
            return
        try:
            self._st = svcmode.run(script)
        except Exception as e:
            return say(self, str(e), True, "الحماية")
        self._busy, self._cb, self._n = True, done, 0
        self.prog.show(); self.prog.setValue(5); self.prog_t.setText(T("بانتظار موافقة ويندوز…"))
        self._poll = QTimer(self); self._poll.timeout.connect(self._tick); self._poll.start(700)

    def _tick(self):
        self._n += 1
        pct, text, fin, err = netsys.read_status(self._st)
        self.prog.setValue(max(5, pct)); self.prog_t.setText(T(text))
        if fin or self._n > 200:
            self._poll.stop(); self._busy = False; self.prog.hide()
            self._cb(err or (None if fin else "انتهت المهلة"))


class PortsPage(_Elevated, Page):
    def __init__(self, repo, lc, win=None, conn_file=None):
        super().__init__(repo, lc, "مراقبة البورتات والحماية", "كل البورتات المفتوحة على السيرفر — مين بيستخدمها، مين بيقدر يوصلها، وخطورتها — وتعديلها بضغطة")
        self.win, self.conn_file, self.items, self._busy = win, conn_file, [], False
        c, cv = _card("", "")
        r = QHBoxLayout()
        self.b_scan = icon_btn("🔍 فحص البورتات الآن", self.scan, "refresh", "", "", primary=True)
        self.b_fixall = icon_btn("🛡 إغلاق كل البورتات الخطرة", self.fix_all, "shield", "", "", perm="dbsettings")
        r.addWidget(self.b_scan); r.addWidget(self.b_fixall); r.addStretch()
        self.auto = QCheckBox(T("فحص تلقائي كل ساعة + تنبيه لو انفتح بورت جديد")); self.auto.setChecked((repo.setting("ports_watch", "1") or "1") == "1")
        self.auto.toggled.connect(lambda on: repo.set_setting("ports_watch", "1" if on else "0")); r.addWidget(self.auto)
        cv.addLayout(r)
        self.prog = QProgressBar(); self.prog.setRange(0, 100); self.prog.setFixedHeight(8); self.prog.setTextVisible(False); self.prog.hide(); cv.addWidget(self.prog)
        self.prog_t = QLabel(""); self.prog_t.setObjectName("hint"); cv.addWidget(self.prog_t)
        self.v.addWidget(c)
        g = QGridLayout(); g.setSpacing(10)
        self.k = {}
        for i, (key, t, sub) in enumerate((("open", "بورتات مفتوحة", "على هذا السيرفر"), ("high", "خطرة", "تحتاج إغلاق أو تقييد"), ("med", "متوسطة", "يُفضّل تقييدها"),
                                           ("lan", "للشبكة المحلية فقط", "محمية ✔"), ("all", "مفتوحة للكل", "تأكد أنها مقصودة"), ("score", "تقييم الحماية", ""))):
            self.k[key] = _Kpi(t, sub); g.addWidget(self.k[key], 0, i)
        self.v.addLayout(g)
        tc, tcv = _card("البورتات المفتوحة", "مرتّبة حسب الخطورة — اختر الإجراء لكل بورت ثم «تطبيق التغييرات»")
        self.t = _table(["البورت", "النوع", "البرنامج / الخدمة", "مين بيوصله", "الخطورة", "الشرح", "الإجراء"], 5); self.t.setMinimumHeight(340)
        tcv.addWidget(self.t)
        br = QHBoxLayout()
        self.note = QLabel(T("بورتات البرنامج (SQL، الاكتشاف، الجوال) محمية من الإغلاق حتى لا ينقطع الاتصال. وكل تغيير له «تراجع».")); self.note.setObjectName("hint")
        br.addWidget(self.note, 1); br.addWidget(icon_btn("تطبيق التغييرات", self.apply, "check", "", "", perm="dbsettings", primary=True)); tcv.addLayout(br)
        self.v.addWidget(tc, 1)

    def _ports(self):
        mp = int(self.repo.num_setting("mobile_port", 8787)) if self.repo.setting("mobile_enabled", "0") == "1" else None
        ep = int(self.repo.num_setting("ext_port", 0) or 0) if self.repo.setting("ext_on", "0") == "1" else None
        return netsec.sql_port(self.conn_file), mp, ep

    def refresh(self):
        if not self.items and not self._busy:
            QTimer.singleShot(200, self.scan)

    def scan(self):
        if not netsys.is_windows():
            self.prog_t.setText(T("فحص البورتات يعمل على ويندوز فقط")); return
        self.b_scan.setEnabled(False); self.prog_t.setText(T("جارِ فحص البورتات…"))
        sp, mp, ep = self._ports()
        run_bg(self, lambda: portmon.analyze(portmon.raw_scan(), sp, mp, ep), self._scanned)

    def _scanned(self, items, err):
        self.b_scan.setEnabled(True)
        if err:
            self.prog_t.setText(T("تعذّر الفحص: ") + str(err)[:120]); return
        self.prog_t.setText("")
        self.show_items(items or [])
        try:
            portmon.watch(self.repo, self.items)
        except Exception:
            pass

    def show_items(self, items):
        self.items = items
        sm = portmon.summary(items)
        for key in ("open", "high", "med", "lan", "all"):
            lvl = "bad" if key == "high" and sm[key] else ("warn" if key in ("med", "all") and sm[key] else ("ok" if key == "lan" else "info"))
            self.k[key].put(str(sm[key]), self.k[key].sub.text(), lvl)
        sc = sm["score"]; self.k["score"].put("%d%%" % sc, "ممتاز" if sc >= 90 else ("يحتاج إصلاح" if sc < 70 else "جيد"), "ok" if sc >= 90 else ("bad" if sc < 70 else "warn"))
        self.t.setRowCount(0); self.combos = []
        for it in items:
            i = self.t.rowCount(); self.t.insertRow(i)
            cells = [str(it["port"]), it["proto"], it["service"] + ("" if it["service"] == it["procs"] or not it["procs"] else "  (%s)" % it["procs"]),
                     T(portmon.EXPO_AR.get(it["exposure"], it["exposure"])), None, T(it["note"] or "—"), None]
            for c, val in enumerate(cells):
                if c == 4:
                    txt, fg, bg = LEVEL_UI.get(it["level"], LEVEL_UI[portmon.INFO]); self.t.setCellWidget(i, c, _chip(txt, fg, bg)); continue
                if c == 6:
                    cb = QComboBox()
                    for k, label in OPS:
                        if it["protected"] and k in ("close", "allow_ip"):
                            continue
                        cb.addItem(T(label), k)
                    self.t.setCellWidget(i, c, cb); self.combos.append((it, cb)); continue
                x = QTableWidgetItem(val)
                if c == 0:
                    f = x.font(); f.setBold(True); x.setFont(f)
                if c == 3 and it["exposure"] == "all":
                    x.setForeground(QColor("#B45309"))
                self.t.setItem(i, c, x)
        self.t.resizeRowsToContents()

    def _run(self, actions, title):
        sp, mp, _ = self._ports()
        try:
            actions = portmon.validate(actions, sp, mp)
        except ValueError as e:
            return say(self, str(e), True, title)
        if not actions:
            return say(self, "لا توجد تغييرات.", False, title)
        txt = "\n".join("• %s/%s ← %s" % (a["proto"], a["port"], dict(OPS)[a["op"]].rstrip("…") + ((" " + a["ip"]) if a.get("ip") else "")) for a in actions)
        if not ask(self, "سيُطبَّق على الجدار الناري:\n%s\nمتابعة؟ (تظهر موافقة ويندوز)" % txt):
            return

        def done(err):
            if err:
                say(self, "بعض التغييرات تعذّرت: %s" % err, True, title)
            else:
                self.log("مراقبة البورتات: " + "، ".join("%s %s" % (a["op"], a["port"]) for a in actions))
            self.scan()
        self._elevated(portmon.action_script(actions), done)

    def apply(self):
        if not self.need("dbsettings"):
            return
        acts = []
        for it, cb in self.combos:
            op = cb.currentData()
            if op == "keep":
                continue
            a = {"op": op, "proto": it["proto"], "port": it["port"]}
            if op == "allow_ip":
                ip, ok = QInputDialog.getText(self, T("السماح لعنوان محدد"), T("العنوان أو الشبكة المسموحة للبورت %s (مثال 192.168.1.50 أو 10.0.0.0/24):") % it["port"])
                if not ok or not ip.strip():
                    continue
                a["ip"] = ip.strip()
            acts.append(a)
        self._run(acts, "تطبيق التغييرات")

    def fix_all(self):
        if self.need("dbsettings"):
            self._run(portmon.fix_all_actions(self.items), "إغلاق البورتات الخطرة")


class ExtAccessPage(Page):
    def __init__(self, repo, lc, win=None, conn_file=None):
        super().__init__(repo, lc, "تطبيق الجوال من خارج الشركة", "الموظف والمدير يستخدمون التطبيق من أي مكان على الإنترنت — بضغطة تفعيل واحدة وحماية عالية")
        self.win, self.conn_file = win, conn_file
        g = lambda k, d="": repo.setting(k, d)
        top = QHBoxLayout()
        sc, scv = _card("", "")
        h = QHBoxLayout()
        self.sw = QCheckBox(T("تفعيل الوصول من الإنترنت")); self.sw.setStyleSheet("font-size:16px;font-weight:900"); self.sw.setChecked(g("ext_on", "0") == "1")
        h.addWidget(self.sw); h.addStretch(); self.st_chip = _chip("…", "#334155", "#F1F5F9"); h.addWidget(self.st_chip); scv.addLayout(h)
        self.info = QLabel(""); self.info.setStyleSheet("font-size:13px"); self.info.setWordWrap(True); scv.addWidget(self.info)
        self.info2 = QLabel(""); self.info2.setObjectName("hint"); self.info2.setWordWrap(True); scv.addWidget(self.info2)
        top.addWidget(sc, 3)
        qc, qcv = _card("", "")
        ql = QLabel(T("بعد التفعيل: أنشئ «رمز ربط خارجي» من صفحة «ربط الجوال» — الجوال يحفظ العنوان الداخلي والخارجي معاً ويتنقّل بينهما وحده."))
        ql.setWordWrap(True); ql.setObjectName("hint"); qcv.addWidget(ql)
        qcv.addWidget(icon_btn("فتح «ربط الجوال»", lambda: self.win.open("mobile") if self.win else None, "phone", "", ""))
        top.addWidget(qc, 2); self.v.addLayout(top)
        oc, ocv = _card("طريقة فتح الاتصال", "")
        og = QGridLayout(); og.setSpacing(12); self.modes = {}
        opts = [("upnp", "① تلقائي (UPnP) — موصى به", "البرنامج يطلب من الراوتر يفتح البورت ويوجّهه للسيرفر لحاله، ويجدّده كل ساعة. يحتاج UPnP مفعّل بالراوتر."),
                ("manual", "② يدوي من الراوتر", "البرنامج يعطيك القيم بالضبط (البورت وعنوان السيرفر) لتفتحها من إعدادات الراوتر (Port Forwarding)."),
                ("tunnel", "③ نفق آمن بدون فتح بورتات", "Tailscale/VPN: ما في ولا بورت مفتوح بالراوتر — الأعلى أماناً، ويعمل حتى مع CGNAT.")]
        for i, (k, tt, dd) in enumerate(opts):
            f = QFrame(); f.setObjectName("card"); fv = QVBoxLayout(f)
            rb = QRadioButton(T(tt)); rb.setStyleSheet("font-weight:900;font-size:13.5px"); fv.addWidget(rb); self.modes[k] = rb
            dl = QLabel(T(dd)); dl.setWordWrap(True); dl.setStyleSheet("color:#475569;font-size:12px"); fv.addWidget(dl); fv.addStretch()
            og.addWidget(f, 0, i)
        self.modes.get(g("ext_mode", "upnp") or "upnp", self.modes["upnp"]).setChecked(True)
        ocv.addLayout(og); self.v.addWidget(oc)
        pc, pcv = _card("الحماية للاتصال الخارجي", "تعمل دائماً مع الوصول من الإنترنت")
        pg = QGridLayout()
        fixed = ["تشفير TLS (https) بشهادة مثبّتة داخل التطبيق ✔", "بورت التطبيق فقط مفتوح — SQL وباقي البورتات مقفولة للإنترنت ✔",
                 "حظر تلقائي لأي عنوان يخطئ عدة مرات ✔", "الجوالات المرتبطة بالبرنامج فقط — كل طلب موقّع ✔",
                 "إشعار لجوال المدير وتيليجرام عند دخول من عنوان جديد ✔"]
        for i, tx in enumerate(fixed):
            lb = QLabel(T(tx)); lb.setStyleSheet("color:#047857;font-weight:700"); pg.addWidget(lb, i // 2, i % 2)
        self.hours = QCheckBox(T("إغلاق الوصول الخارجي تلقائياً خارج ساعات الدوام")); self.hours.setChecked(g("ext_hours_only", "0") == "1")
        self.hours_t = QLineEdit(g("ext_hours", "06:00-20:00") or "06:00-20:00"); self.hours_t.setLayoutDirection(Qt.LeftToRight); self.hours_t.setMaximumWidth(130)
        hh = QHBoxLayout(); hh.addWidget(self.hours); hh.addWidget(self.hours_t); hh.addStretch(); pg.addLayout(hh, 3, 0, 1, 2)
        pcv.addLayout(pg)
        hr = QHBoxLayout()
        hr.addWidget(QLabel(T("البورت الخارجي:"))); self.port = QSpinBox(); self.port.setRange(1024, 65535); self.port.setLayoutDirection(Qt.LeftToRight)
        self.port.setValue(int(float(g("ext_port", "48787") or 48787))); hr.addWidget(self.port)
        hr.addWidget(QLabel(T("الاسم الثابت (DuckDNS):"))); self.ddns = QLineEdit(g("ext_ddns", "")); self.ddns.setPlaceholderText("aurex-company"); self.ddns.setLayoutDirection(Qt.LeftToRight); hr.addWidget(self.ddns, 1)
        self.tok = QLineEdit(); self.tok.setEchoMode(QLineEdit.Password); self.tok.setPlaceholderText(T("رمز DuckDNS (اختياري)")); self.tok.setLayoutDirection(Qt.LeftToRight); hr.addWidget(self.tok, 1)
        hr.addWidget(icon_btn("فحص من الإنترنت", self.test, "refresh", "", ""))
        hr.addWidget(icon_btn("حفظ وتفعيل", self.save, "check", "", "", perm="automation", primary=True))
        pcv.addLayout(hr)
        self.steps = QLabel(""); self.steps.setWordWrap(True); self.steps.setStyleSheet("color:#334155;font-size:12.5px"); pcv.addWidget(self.steps)
        self.v.addWidget(pc); self.v.addStretch(1)

    def refresh(self):
        import json
        on = self.repo.setting("ext_on", "0") == "1"
        last = json.loads(self.repo.setting("ext_last", "{}") or "{}")
        txt, fg, bg = ("● يعمل من الخارج", "#047857", "#DCFCE7") if on else ("○ داخل الشركة فقط", "#64748B", "#F1F5F9")
        self.st_chip.setText(T(txt)); self.st_chip.setStyleSheet("background:%s;color:%s;border-radius:9px;padding:3px 10px;font-weight:800" % (bg, fg))
        if on:
            self.info.setText("<b>%s</b> %s &nbsp;·&nbsp; <b>%s</b> %s &nbsp;·&nbsp; <b>%s</b> %s ← %s" % (
                T("العنوان للجوالات:"), self.repo.setting("mobile_external", ""), T("عنوان الإنترنت:"), last.get("public", "—"),
                T("البورت الخارجي:"), self.repo.setting("ext_port", ""), int(self.repo.num_setting("mobile_port", 8787))))
        else:
            self.info.setText(T("الجوالات تعمل داخل شبكة الشركة فقط. فعّل الوصول من الإنترنت ليعمل التطبيق من أي مكان."))

    def _mode(self):
        return next(k for k, rb in self.modes.items() if rb.isChecked())

    def save(self):
        if not self.need("automation"):
            return
        r = self.repo
        r.set_setting("ext_hours_only", "1" if self.hours.isChecked() else "0"); r.set_setting("ext_hours", self.hours_t.text().strip() or "06:00-20:00")
        if not self.sw.isChecked():
            extaccess.disable(r); self.log("إيقاف الوصول الخارجي للجوال"); self.refresh(); self.steps.setText(T("تم الإيقاف — البورت أُغلق على الراوتر."))
            if self.win:
                self.win.apply_mobile()
            return
        if r.setting("mobile_enabled", "0") != "1":
            return say(self, "فعّل «ربط الجوال» أولاً.", True, "الوصول الخارجي")
        if self.tok.text().strip():
            r.set_secret("ddns_token", self.tok.text().strip())
        mode, port, ddns, tok = self._mode(), self.port.value(), self.ddns.text().strip(), self.tok.text().strip() or r.secret("ddns_token")
        self.steps.setText(T("جارِ التفعيل…"))

        def done(rep, err):
            if err:
                self.steps.setText(T("تعذّر: ") + str(err)); return
            self.steps.setText("<br>".join("• " + T(s) for s in rep["steps"]))
            if rep["ok"]:
                self.log("تفعيل الوصول الخارجي للجوال (%s) %s" % (mode, rep["address"]))
                if self.win:
                    self.win.apply_mobile()
            self.refresh()
        run_bg(self, lambda: extaccess.enable(r, mode, port, ddns, tok), done)

    def test(self):
        addr = self.repo.setting("mobile_external", "")
        if not addr:
            return say(self, "فعّل الوصول الخارجي أولاً.", True, "الفحص")
        self.info2.setText(T("جارِ الفحص…"))

        def done(res, err):
            ok, ms = res if res else (False, None)
            self.info2.setText(T("✔ وصل خلال %d ms — البورت مفتوح وموجّه للسيرفر") % ms if ok else
                               T("✖ لم يصل. بعض الراوترات لا تسمح بالفحص من داخل الشبكة — جرّب من بيانات الجوال (بدون واي فاي)."))
        run_bg(self, lambda: extaccess.test_reach(addr), done)
