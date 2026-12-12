# -*- coding: utf-8 -*-
"""100.20.0 — صفحة «حماية السيرفر والتشغيل التلقائي» (السيرفر الرئيسي فقط):
① تشغيل البرنامج بعد إقلاع السيرفر بدون تسجيل دخول ويندوز  ② صيانة SQL تلقائية  ③ حماية الشبكة والمنافذ."""
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QHBoxLayout, QLabel, QProgressBar, QSpinBox, QTableWidgetItem

from .. import health, netsec, netsys, svcmode, vault
from ..i18n import T
from .pages import Page, ask, icon_btn, run_bg, say
from .syscenter import STATUS_UI, _card, _chip
from .netdiag_page import _table


class SecSrvPage(Page):
    def __init__(self, repo, lc, win=None, conn_file=None):
        super().__init__(repo, lc, "حماية السيرفر والتشغيل التلقائي",
                         "يشتغل لحاله بعد إقلاع السيرفر بدون تسجيل دخول، يصلح SQL تلقائياً، ومنافذ الشبكة محمية")
        self.win, self.conn_file = win, conn_file
        self.role = getattr(win, "net_role", "main") if win else "main"
        self._st, self._st_cb, self._busy = None, None, False
        # ① وضع الخدمة
        c1, v1 = _card("① التشغيل التلقائي بدون تسجيل دخول ويندوز",
                       "بعد إطفاء السيرفر أو انقطاع الكهرباء: أول ما يقلع الجهاز يشتغل البرنامج مخفياً ويقوم بكل الأعمال الآلية (سحب البصمات، "
                       "تيليجرام، خادم الجوال، النسخ الاحتياطي، الصيانة) — بدون ما يدخل أحد على ويندوز، والشاشة تبقى مقفولة.")
        r = QHBoxLayout()
        self.svc_chip = _chip("…", "#334155", "#F1F5F9"); r.addWidget(self.svc_chip)
        self.svc_info = QLabel(""); self.svc_info.setObjectName("hint"); self.svc_info.setWordWrap(True); r.addWidget(self.svc_info, 1)
        self.b_on = icon_btn("تفعيل التشغيل بدون تسجيل دخول", self.svc_on, "check", "", "", perm="dbsettings", primary=True)
        self.b_off = icon_btn("إيقاف", self.svc_off, "shield", "", "", perm="dbsettings")
        r.addWidget(self.b_on); r.addWidget(self.b_off); v1.addLayout(r)
        n = QLabel(T("عند التفعيل تظهر نافذة ويندوز تطلب كلمة سر حساب ويندوز هذا مرة واحدة — يحفظها ويندوز نفسه ولا يراها البرنامج. "
                     "وفعّل من BIOS «Restore on AC Power Loss = Power On» حتى يشتغل الجهاز وحده بعد رجوع الكهرباء."))
        n.setWordWrap(True); n.setStyleSheet("color:#475569;font-size:11.5px"); v1.addWidget(n)
        self.v.addWidget(c1)
        # ② الصيانة التلقائية
        c2, v2 = _card("② صيانة SQL التلقائية",
                       "أثناء العمل: فحص خفيف كل 30 دقيقة وإصلاح فوري لما لا يزعج المستخدمين. ليلاً: الإعدادات الكاملة وإصلاح أي تلف (نسخة احتياطية أولاً). "
                       "وعند تشغيل السيرفر: لو SQL لم يقم — يشغّل الخدمة وينتظرها ويصلح القاعدة ثم يفتح البرنامج. لا يحذف أي بيانات أبداً.")
        r2 = QHBoxLayout()
        self.heal = QCheckBox(T("صيانة تلقائية أثناء العمل (كل 30 دقيقة)")); self.heal.setChecked((repo.setting("auto_heal", "1") or "1") == "1")
        self.heal.toggled.connect(lambda on: self.need("dbsettings") and repo.set_setting("auto_heal", "1" if on else "0"))
        r2.addWidget(self.heal); r2.addWidget(_chip("✔ صيانة SQL عند تشغيل السيرفر: دائماً", "#047857", "#DCFCE7")); r2.addStretch()
        v2.addLayout(r2)
        self.m_rep = QLabel(""); self.m_rep.setWordWrap(True); self.m_rep.setStyleSheet("color:#475569;font-size:12px"); v2.addWidget(self.m_rep)
        self.v.addWidget(c2)
        # ③ حماية الشبكة والمنافذ
        c3, v3 = _card("③ حماية الشبكة والمنافذ", "منفذ خاص لـ SQL، الجدار الناري للشبكة المحلية فقط، إيقاف المنافذ والخدمات غير اللازمة — والأجهزة الفرعية تكتشف المنفذ الجديد تلقائياً")
        r3 = QHBoxLayout()
        r3.addWidget(QLabel(T("منفذ SQL Server:")))
        self.port = QSpinBox(); self.port.setRange(1024, 65535); self.port.setLayoutDirection(Qt.LeftToRight)
        self.port.setValue(self._port()); r3.addWidget(self.port)
        self.subnet = QCheckBox(T("الشبكة المحلية فقط")); self.subnet.setChecked(True)
        self.browser = QCheckBox(T("إيقاف SQL Browser")); self.browser.setChecked(True)
        self.cmdshell = QCheckBox(T("إيقاف xp_cmdshell")); self.cmdshell.setChecked(True)
        for w in (self.subnet, self.browser, self.cmdshell):
            r3.addWidget(w)
        r3.addStretch()
        self.b_sec = icon_btn("تطبيق الحماية", self.harden, "shield", "", "", perm="dbsettings", primary=True); r3.addWidget(self.b_sec)
        self.b_chk = icon_btn("فحص", self.check, "refresh", "", ""); r3.addWidget(self.b_chk)
        v3.addLayout(r3)
        self.prog = QProgressBar(); self.prog.setRange(0, 100); self.prog.setFixedHeight(8); self.prog.setTextVisible(False); self.prog.hide(); v3.addWidget(self.prog)
        self.prog_t = QLabel(""); self.prog_t.setObjectName("hint"); v3.addWidget(self.prog_t)
        self.t = _table(["الفحص", "الحالة", "التفاصيل"], 2); self.t.setMinimumHeight(250); v3.addWidget(self.t)
        self.v.addWidget(c3, 1)

    def _port(self):
        try:
            return netsec.sql_port(self.conn_file)
        except Exception:
            return netsys.SQL_PORT

    # ---------------------------------------------------------------- عرض
    def refresh(self):
        self.show_svc(svcmode.task_installed(), svcmode.service_running())
        r = self.repo.setting("maint_report", "") or ""
        self.m_rep.setText(T("آخر صيانة ليلية: ") + (r.replace(" | ", " — ") if r else T("لم تُنفّذ بعد")))
        if not self.t.rowCount():
            QTimer.singleShot(200, self.check)

    def show_svc(self, installed, running):
        txt, fg, bg = (("● مفعّل ويعمل", "#047857", "#DCFCE7") if installed and running else
                       (("● مفعّل — يبدأ مع الإقلاع القادم", "#B45309", "#FEF3C7") if installed else ("○ غير مفعّل", "#64748B", "#F1F5F9")))
        self.svc_chip.setText(T(txt)); self.svc_chip.setStyleSheet("background:%s;color:%s;border-radius:9px;padding:3px 10px;font-weight:800" % (bg, fg))
        remembered = bool(vault.supported() and vault.recall("dbpass"))
        info = ("الأعمال الآلية تعمل من الخدمة — هذه النافذة واجهة فقط" if running else
                "بعد الإقلاع يعمل البرنامج مخفياً قبل تسجيل الدخول")
        if not remembered and vault.supported():
            info = "⚠ كلمة سر القاعدة غير محفوظة بحساب ويندوز هذا — فعّل «تذكّر كلمة السر» عند فتح البرنامج، وإلا لن تفتح الخدمة القاعدة"
        self.svc_info.setText(T(info))
        self.b_on.setVisible(not installed); self.b_off.setVisible(installed)

    def show_checks(self, res):
        self.t.setRowCount(0)
        for r in res:
            i = self.t.rowCount(); self.t.insertRow(i)
            self.t.setItem(i, 0, QTableWidgetItem(T(r["title"])))
            text, fg, bg = STATUS_UI[r["status"]]; self.t.setCellWidget(i, 1, _chip(text, fg, bg))
            self.t.setItem(i, 2, QTableWidgetItem(T(r["detail"]) + ("   🔧" if r.get("fix") and r["status"] in (health.WARN, health.BAD) else "")))

    def check(self):
        mp = self.repo.setting("mobile_port", "8787") if self.repo.setting("mobile_enabled", "0") == "1" else None
        run_bg(self, lambda: netsec.audit(self.repo.db, self.conn_file, mp), lambda res, err: self.show_checks(res or []) if not err else None)

    # ---------------------------------------------------------------- عمليات بصلاحية مدير
    def _elevated(self, script, title, done):
        if self._busy:
            return
        try:
            self._st = svcmode.run(script)
        except Exception as e:
            return say(self, str(e), True, title)
        self._busy, self._st_cb, self._t0 = True, done, 0
        self.prog.show(); self.prog.setValue(5); self.prog_t.setText(T("بانتظار موافقة ويندوز…"))
        self._poll = QTimer(self); self._poll.timeout.connect(self._tick); self._poll.start(700)

    def _tick(self):
        self._t0 += 1
        pct, text, fin, err = netsys.read_status(self._st)
        self.prog.setValue(max(5, pct)); self.prog_t.setText(T(text))
        if fin or self._t0 > 260:
            self._poll.stop(); self._busy = False; self.prog.hide()
            self._st_cb(err or (None if fin else "انتهت المهلة"))

    def svc_on(self):
        if not self.need("dbsettings"):
            return
        if not netsys.is_windows():
            return say(self, "متاح على ويندوز فقط.", True, "وضع الخدمة")
        if vault.supported() and not vault.recall("dbpass"):
            return say(self, "فعّل أولاً «تذكّر كلمة السر» لقاعدة البيانات (عند فتح البرنامج)، حتى تقدر الخدمة تفتح القاعدة بعد الإقلاع.", True, "وضع الخدمة")
        if not ask(self, "سيظهر طلب موافقة ويندوز ثم نافذة كلمة سر حساب ويندوز (مرة واحدة). بعدها سيُعاد تشغيل البرنامج. متابعة؟"):
            return

        def done(err):
            if err:
                return say(self, "تعذّر التفعيل: %s" % err, True, "وضع الخدمة")
            self.repo.set_setting("svc_mode", "1"); self.log("تفعيل تشغيل البرنامج بدون تسجيل دخول ويندوز")
            from . import bgmode
            bgmode.set_autostart(False)
            say(self, "تم ✔ البرنامج يعمل الآن كخدمة، وسيشتغل وحده بعد كل إقلاع. سيُعاد فتح هذه النافذة كواجهة.", False, "وضع الخدمة")
            if self.win and hasattr(self.win, "restart_app"):
                self.win.restart_app()
        self._elevated(svcmode.install_script("__STATUS__"), "وضع الخدمة", done)

    def svc_off(self):
        if not self.need("dbsettings") or not ask(self, "إيقاف التشغيل بدون تسجيل دخول؟ البرنامج سيعود يعمل بعد تسجيل الدخول فقط."):
            return

        def done(err):
            if err:
                return say(self, "تعذّر الإيقاف: %s" % err, True, "وضع الخدمة")
            self.repo.set_setting("svc_mode", "0"); self.log("إيقاف وضع الخدمة")
            from . import bgmode
            bgmode.set_autostart(True)
            say(self, "تم الإيقاف. سيُعاد تشغيل البرنامج ليتولى الأعمال الآلية.", False, "وضع الخدمة")
            if self.win and hasattr(self.win, "restart_app"):
                self.win.restart_app()
        self._elevated(svcmode.remove_script("__STATUS__"), "وضع الخدمة", done)

    def harden(self):
        if not self.need("dbsettings"):
            return
        if self.role != "main":
            return say(self, "الحماية تُطبَّق من جهاز السيرفر الرئيسي فقط.", True, "الحماية")
        if not netsys.is_windows():
            return say(self, "متاح على ويندوز فقط.", True, "الحماية")
        mp = self.repo.setting("mobile_port", "8787") if self.repo.setting("mobile_enabled", "0") == "1" else None
        try:
            port = netsec.check_port(self.port.value(), mp)
        except ValueError as e:
            return say(self, str(e), True, "الحماية")
        if not ask(self, "سيُطبَّق: منفذ SQL %d، الجدار الناري %s، %s%s\nSQL Server سيُعاد تشغيله (ثوانٍ) والأجهزة الفرعية تكتشف المنفذ الجديد تلقائياً. متابعة؟" % (
                port, "للشبكة المحلية فقط" if self.subnet.isChecked() else "مفتوح", "إيقاف SQL Browser، " if self.browser.isChecked() else "",
                "إيقاف xp_cmdshell" if self.cmdshell.isChecked() else "")):
            return

        def done(err):
            if err:
                return say(self, "تعذّر التطبيق: %s" % err, True, "الحماية")
            new = netsec.set_port_in_conf(self.conn_file, port)
            try:
                if "\\" not in new:
                    self.repo.db.retarget(new)
            except Exception:
                pass
            self.log("حماية الشبكة: منفذ SQL %d" % port)
            say(self, "تم تطبيق الحماية ✔ منفذ SQL الآن %d. الأجهزة الفرعية تتصل بالمنفذ الجديد تلقائياً خلال دقيقتين." % port, False, "الحماية")
            self.check()
        self._elevated(netsec.harden_script(port, self.subnet.isChecked(), self.browser.isChecked(), self.cmdshell.isChecked()), "الحماية", done)
