# -*- coding: utf-8 -*-
"""100.21.0 — «مراقبة البورتات والحماية» (السيرفر الرئيسي فقط). الوصول الخارجي للجوال صار في «ربط جوال المدير» (100.25.0)."""
from PySide6.QtCore import QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QProgressBar, QTableWidgetItem)

from .. import netsec, netsys, portmon, svcmode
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
        super().__init__(repo, lc, "مراقبة البورتات والحماية", "كل المنافذ المفتوحة على السيرفر، ومن يستخدمها ومن يمكنه الوصول إليها وخطورتها، مع تعديلها بضغطة")
        self.win, self.conn_file, self.items, self._busy = win, conn_file, [], False
        c, cv = _card("", "")
        r = QHBoxLayout()
        self.b_scan = icon_btn("فحص البورتات الآن", self.scan, "refresh", "", "", primary=True)
        self.b_fixall = icon_btn("إغلاق كل البورتات الخطرة", self.fix_all, "shield", "", "", perm="dbsettings")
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
                                           ("lan", "للشبكة المحلية فقط", "محمية ✓"), ("all", "مفتوحة للكل", "تأكد أنها مقصودة"), ("score", "تقييم الحماية", ""))):
            self.k[key] = _Kpi(t, sub); g.addWidget(self.k[key], 0, i)
        self.v.addLayout(g)
        tc, tcv = _card("البورتات المفتوحة", "مرتّبة حسب الخطورة: اختر الإجراء لكل بورت ثم «تطبيق التغييرات»")
        self.t = _table(["البورت", "النوع", "البرنامج / الخدمة", "المستلمون", "الخطورة", "الشرح", "الإجراء"], 5); self.t.setMinimumHeight(340)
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
        if not getattr(self, "combos", None):                # قبل أول فحص ما في قائمة بورتات (كان يطلع خطأ)
            return say(self, "اضغط «فحص البورتات الآن» أولاً، ثم اختر الإجراء لكل بورت.", False, "تطبيق التغييرات")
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


