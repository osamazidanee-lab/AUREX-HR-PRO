# -*- coding: utf-8 -*-
"""100.18.0 — صفحة «فحص الشبكة وقاعدة SQL»: تظهر فقط بعد تحويل النسخة إلى شبكة (سيرفر رئيسي/جهاز فرعي).
① فحص الاتصال بين الأجهزة وسرعة الشبكة  ② فحص قاعدة SQL Server من كل المشاكل  ③ إصلاح وتسريع بدون حذف أي بيانات."""
from datetime import date, timedelta

from PySide6.QtCore import QPointF, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import (QCheckBox, QComboBox, QFrame, QTimeEdit, QWidget, QGridLayout, QHBoxLayout, QHeaderView, QLabel, QProgressBar, QTableWidget,
                               QTableWidgetItem, QVBoxLayout)

from .. import health, netdiag, netwatch, sqldoctor
from ..i18n import T
from . import theme
from .pages import Page, ask, icon_btn, run_bg, say
from .syscenter import STATUS_UI, _card, _chip

COL = {"ok": "#047857", "warn": "#B45309", "bad": "#BE123C", "info": "#334155"}


class _Kpi(QFrame):
    def __init__(self, title, sub):
        super().__init__(); self.setObjectName("card")
        self.setStyleSheet("QFrame#card{background:#FFFFFF;border:1px solid #E2E8F0;border-radius:16px}")
        v = QVBoxLayout(self); v.setContentsMargins(14, 10, 14, 10); v.setSpacing(2)
        t = QLabel(T(title)); t.setStyleSheet("color:#475569;font-weight:800;font-size:12px"); v.addWidget(t)
        self.val = QLabel("—"); self.val.setStyleSheet("font-size:26px;font-weight:900;color:#0F172A"); v.addWidget(self.val)
        self.sub = QLabel(T(sub)); self.sub.setStyleSheet("color:#64748B;font-size:11px"); self.sub.setWordWrap(True); v.addWidget(self.sub)

    def put(self, val, sub, level="info"):
        self.val.setText(val); self.sub.setText(T(sub))
        c = COL.get(level, "#0F172A")
        self.val.setStyleSheet("font-size:26px;font-weight:900;color:%s" % c)
        self.setStyleSheet("QFrame#card{background:#FFFFFF;border:1px solid %s;border-radius:16px;border-top:4px solid %s}" % ("#E2E8F0", c))


def _table(cols, stretch):
    t = QTableWidget(0, len(cols)); t.setHorizontalHeaderLabels([T(c) for c in cols])
    t.verticalHeader().hide(); t.setEditTriggers(QTableWidget.NoEditTriggers); t.setSelectionBehavior(QTableWidget.SelectRows)
    hh = t.horizontalHeader()
    for i in range(len(cols)):
        hh.setSectionResizeMode(i, QHeaderView.Stretch if i == stretch else QHeaderView.ResizeToContents)
    return t


LINE_COLORS = ["#2563EB", "#059669", "#D97706", "#7C3AED", "#DB2777", "#0891B2", "#65A30D", "#DC2626", "#475569", "#B45309"]


class QualityChart(QWidget):
    """100.19.0: رسم جودة الشبكة على مدار اليوم — خط لكل جهاز (زمن رد القاعدة)، وعلامة حمراء عند الانقطاع."""
    CAP = 200.0

    def __init__(self):
        super().__init__(); self.data = {}; self.setMinimumHeight(250); self.setLayoutDirection(Qt.LeftToRight)

    def set_data(self, data):
        self.data = data or {}; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        l, r, t, b = 46, 14, 14, 54
        cw, ch = W - l - r, H - t - b
        p.fillRect(self.rect(), QColor("#FFFFFF"))
        p.setFont(QFont(self.font().family(), 8))
        # نطاقات اللون: أخضر ممتاز، أصفر بطيء
        def y(v):
            v = min(self.CAP, max(0.0, v))
            return t + ch - ch * (v / self.CAP) ** 0.5
        p.fillRect(QRectF(l, y(netwatch.WARN_MS), cw, y(0) - y(netwatch.WARN_MS)), QColor(16, 185, 129, 18))
        p.fillRect(QRectF(l, y(netwatch.SLOW_MS), cw, y(netwatch.WARN_MS) - y(netwatch.SLOW_MS)), QColor(245, 158, 11, 18))
        p.setPen(QPen(QColor("#E2E8F0"), 1))
        for v in (0, 5, 25, 60, 120, 200):
            p.drawLine(QPointF(l, y(v)), QPointF(l + cw, y(v)))
            p.setPen(QColor("#64748B")); p.drawText(QRectF(0, y(v) - 7, l - 6, 14), Qt.AlignRight | Qt.AlignVCenter, "%d" % v); p.setPen(QPen(QColor("#E2E8F0"), 1))
        for hh in range(0, 25, 2):
            x = l + cw * hh / 24.0
            p.drawLine(QPointF(x, t), QPointF(x, t + ch))
            p.setPen(QColor("#64748B")); p.drawText(QRectF(x - 16, t + ch + 3, 32, 14), Qt.AlignCenter, "%02d" % hh); p.setPen(QPen(QColor("#E2E8F0"), 1))
        p.setPen(QColor("#475569")); p.drawText(QRectF(4, t - 13, 40, 12), Qt.AlignLeft | Qt.AlignAbsolute, "ms")
        if not self.data:
            p.setPen(QColor("#94A3B8")); p.setFont(QFont(self.font().family(), 11))
            p.drawText(QRectF(l, t, cw, ch), Qt.AlignCenter, T("لا توجد قياسات لهذا اليوم بعد، كل جهاز يسجّل كل 5 دقائق"))
            return
        lx = l
        for i, (host, pts) in enumerate(sorted(self.data.items())):
            c = QColor(LINE_COLORS[i % len(LINE_COLORS)])
            path, started = QPainterPath(), False
            for m, v in pts:
                x = l + cw * m / 1440.0
                if v is None:
                    started = False
                    p.setPen(Qt.NoPen); p.setBrush(QColor("#DC2626")); p.drawEllipse(QPointF(x, t + ch - 3), 3.5, 3.5)
                    continue
                if not started:
                    path.moveTo(x, y(v)); started = True
                else:
                    path.lineTo(x, y(v))
            p.setBrush(Qt.NoBrush); p.setPen(QPen(c, 2.2)); p.drawPath(path)
            p.setBrush(c); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(lx + 6, H - 14), 5, 5)
            p.setPen(QColor("#0F172A")); tw = p.fontMetrics().horizontalAdvance(host) + 26
            p.drawText(QRectF(lx + 14, H - 22, tw, 16), Qt.AlignLeft | Qt.AlignAbsolute | Qt.AlignVCenter, host); lx += tw + 4
        p.setBrush(QColor("#DC2626")); p.setPen(Qt.NoPen); p.drawEllipse(QPointF(lx + 6, H - 14), 4, 4)
        p.setPen(QColor("#B91C1C")); p.drawText(QRectF(lx + 14, H - 22, 120, 16), Qt.AlignLeft | Qt.AlignAbsolute | Qt.AlignVCenter, T("انقطاع"))


class NetDiagPage(Page):
    def __init__(self, repo, lc, win=None, conn_file=None):
        super().__init__(repo, lc, "فحص الشبكة وقاعدة SQL", "الاتصال بين الأجهزة، سرعة الشبكة، وفحص وإصلاح قاعدة SQL Server، بدون حذف أي بيانات")
        self.win, self.conn_file = win, conn_file
        self.role = getattr(win, "net_role", "branch") if win else "branch"
        self.rep, self.sql_res, self._busy = None, [], False
        # --- الإجراءات
        ac, acv = _card("", "")
        r = QHBoxLayout()
        self.b_net = icon_btn("فحص الاتصال وسرعة الشبكة", self.scan_net, "refresh", "", "", primary=True)
        self.b_sql = icon_btn("فحص قاعدة SQL Server", self.scan_sql, "db", "", "")
        self.b_fix = icon_btn("إصلاح وتسريع (بدون حذف بيانات)", self.fix, "check", "", "", perm="dbsettings")
        self.deep = QCheckBox(T("فحص عميق (أبطأ وأدق)"))
        for w in (self.b_net, self.b_sql, self.b_fix):
            r.addWidget(w)
        r.addStretch(); r.addWidget(self.deep); acv.addLayout(r)
        role_txt = {"main": "هذا الجهاز: السيرفر الرئيسي", "branch": "هذا الجهاز: جهاز فرعي متصل بالسيرفر"}.get(self.role, "")
        self.role_lbl = QLabel(T(role_txt)); self.role_lbl.setStyleSheet("color:#1D4ED8;font-weight:800"); acv.addWidget(self.role_lbl)
        if self.role != "main":
            self.b_fix.setToolTip(T("الإصلاح يتم من جهاز السيرفر الرئيسي فقط"))
        self.prog = QProgressBar(); self.prog.setRange(0, 0); self.prog.setFixedHeight(6); self.prog.setTextVisible(False); self.prog.hide(); acv.addWidget(self.prog)
        self.v.addWidget(ac)
        # --- مؤشرات
        g = QGridLayout(); g.setSpacing(10)
        self.k_score = _Kpi("تقييم الشبكة", "اضغط «فحص الاتصال»")
        self.k_lat = _Kpi("زمن الوصول للسيرفر", "ذهاباً وإياباً")
        self.k_stab = _Kpi("ثبات الاتصال", "فقد الحزم والتذبذب")
        self.k_speed = _Kpi("سرعة نقل البيانات", "من السيرفر لهذا الجهاز")
        self.k_sql = _Kpi("سرعة رد SQL Server", "استعلام فعلي")
        self.k_dev = _Kpi("الأجهزة المتصلة", "على نفس السيرفر")
        for i, k in enumerate((self.k_score, self.k_lat, self.k_stab, self.k_speed, self.k_sql, self.k_dev)):
            g.addWidget(k, 0, i)
        self.v.addLayout(g)
        # --- الأجهزة + نصائح
        mid = QHBoxLayout()
        dc, dcv = _card("الاتصال بين الأجهزة", "كل جهاز يعمل على البرنامج، حالته وزمن الوصول إليه")
        self.t_dev = _table(["الجهاز", "الدور", "الفرع", "IP", "الحالة", "زمن الوصول", "آخر اتصال", "المستخدم"], 0)
        self.t_dev.setMinimumHeight(210); dcv.addWidget(self.t_dev); mid.addWidget(dc, 3)
        nc, ncv = _card("النتيجة والنصائح", "")
        self.adv = QLabel(T("—")); self.adv.setWordWrap(True); self.adv.setAlignment(Qt.AlignTop); self.adv.setStyleSheet("font-size:12.5px;line-height:150%")
        ncv.addWidget(self.adv, 1); mid.addWidget(nc, 2)
        self.v.addLayout(mid)
        # --- فحص SQL
        sc, scv = _card("فحص قاعدة SQL Server", "سلامة الملفات، الحماية من انقطاع الكهرباء، السرعة مع عدد مستخدمين كبير، المساحة، الفهارس")
        self.t_sql = _table(["الفحص", "الحالة", "التفاصيل"], 2); self.t_sql.setMinimumHeight(240); scv.addWidget(self.t_sql)
        self.log_box = QLabel(""); self.log_box.setObjectName("hint"); self.log_box.setWordWrap(True); scv.addWidget(self.log_box)
        self.v.addWidget(sc, 1)
        # --- 100.19.0: سجل جودة الشبكة على مدار اليوم
        qc, qcv = _card("جودة الشبكة على مدار اليوم", "كل جهاز يسجّل كل 5 دقائق سرعة استجابة القاعدة، ليبيّن متى وفي أي جهاز يحدث البطء أو الانقطاع (يُحفظ 30 يوماً)")
        qr = QHBoxLayout()
        self.day = QComboBox()
        for i in range(7):
            d = date.today() - timedelta(days=i)
            self.day.addItem(T("اليوم") if i == 0 else (T("أمس") if i == 1 else d.isoformat()), d.isoformat())
        self.day.currentIndexChanged.connect(lambda *_: self.load_quality())
        qr.addWidget(QLabel(T("اليوم:"))); qr.addWidget(self.day); qr.addStretch(); qcv.addLayout(qr)
        qh = QHBoxLayout()
        self.chart = QualityChart(); qh.addWidget(self.chart, 3)
        self.t_q = _table(["الجهاز", "المتوسط", "الأعلى", "انقطاع"], 0); self.t_q.setMinimumWidth(330); qh.addWidget(self.t_q, 2)
        qcv.addLayout(qh)
        self.worst = QLabel(""); self.worst.setWordWrap(True); self.worst.setStyleSheet("color:#475569;font-size:12px"); qcv.addWidget(self.worst)
        self.v.addWidget(qc)
        # --- 100.19.0: الصيانة الليلية التلقائية + تنبيهات تيليجرام
        mc, mcv = _card("الصيانة الليلية والتنبيهات", "السيرفر الرئيسي يرتّب القاعدة كل ليلة ويفحص سلامتها كل جمعة، ويبلّغك على تيليجرام لو انقطع السيرفر أو جهاز فرعي أو بطأت الشبكة")
        mr = QHBoxLayout()
        g = lambda k, d: self.repo.setting(k, d)
        self.m_on = QCheckBox(T("صيانة ليلية تلقائية")); self.m_on.setChecked(g("maint_auto", "1") == "1")
        self.m_at = QTimeEdit(); self.m_at.setLayoutDirection(Qt.LeftToRight); self.m_at.setDisplayFormat("HH:mm")
        from PySide6.QtWidgets import QLineEdit as _LE
        for _le in self.m_at.findChildren(_LE):
            _le.setLayoutDirection(Qt.LeftToRight); _le.setAlignment(Qt.AlignCenter)
        from PySide6.QtCore import QTime
        self.m_at.setTime(QTime.fromString(g("maint_at", "02:30") or "02:30", "HH:mm"))
        self.m_tg = QCheckBox(T("تقرير الصيانة على تيليجرام")); self.m_tg.setChecked(g("maint_tg", "1") == "1")
        self.a_on = QCheckBox(T("تنبيهات الشبكة على تيليجرام")); self.a_on.setChecked(g("net_alerts", "1") == "1")
        for w in (self.m_on, QLabel(T("الساعة")), self.m_at, self.m_tg, self.a_on):
            mr.addWidget(w)
        mr.addStretch()
        mr.addWidget(icon_btn("حفظ", self.save_maint, "save", "", "", perm="dbsettings"))
        self.b_maint = icon_btn("شغّل الصيانة الآن", self.run_maint, "refresh", "", "", perm="dbsettings"); mr.addWidget(self.b_maint)
        mcv.addLayout(mr)
        self.m_rep = QLabel(""); self.m_rep.setWordWrap(True); self.m_rep.setStyleSheet("color:#475569;font-size:12px"); mcv.addWidget(self.m_rep)
        self.v.addWidget(mc)
        self._show_maint()

    def _show_maint(self):
        r = self.repo.setting("maint_report", "") or ""
        self.m_rep.setText(T("آخر صيانة: ") + (r.replace(" | ", " — ") if r else T("لم تُنفّذ بعد (تعمل تلقائياً ليلاً على السيرفر الرئيسي)")))

    def save_maint(self):
        if not self.need("dbsettings"):
            return
        s = self.repo.set_setting
        s("maint_auto", "1" if self.m_on.isChecked() else "0"); s("maint_at", self.m_at.time().toString("HH:mm"))
        s("maint_tg", "1" if self.m_tg.isChecked() else "0"); s("net_alerts", "1" if self.a_on.isChecked() else "0")
        self.log("إعدادات الصيانة الليلية والتنبيهات"); say(self, "تم الحفظ.", False, "الصيانة")

    def run_maint(self):
        if self._busy or not self.need("dbsettings"):
            return
        if self.role != "main":
            return say(self, "الصيانة تعمل من جهاز السيرفر الرئيسي فقط.", True, "الصيانة")
        self._busy_on(True)

        def done(res, err):
            self._busy_on(False)
            if err:
                return say(self, "تعذّرت الصيانة: %s" % err, True, "الصيانة")
            self.log("صيانة يدوية: " + " · ".join(res[0])); self._show_maint()
        run_bg(self, lambda: netwatch.nightly(self.repo), done)

    def load_quality(self):
        day = self.day.currentData() or date.today().isoformat()
        run_bg(self, lambda: (netwatch.series(self.repo.db, day), netwatch.summary(self.repo.db, day), netwatch.worst(self.repo.db, day)), self._q_done)

    def _q_done(self, res, err):
        if err or not res:
            return
        self.show_quality(*res)

    def show_quality(self, ser, summ, worst):
        self.chart.set_data(ser)
        self.t_q.setRowCount(0)
        for h, st in sorted(summ.items()):
            i = self.t_q.rowCount(); self.t_q.insertRow(i)
            vals = [h, "—" if st["avg"] is None else "%.1f ms" % st["avg"], "—" if st["max"] is None else "%.0f ms" % st["max"], str(st["down"])]
            for c, v in enumerate(vals):
                it = QTableWidgetItem(v)
                if c == 3 and st["down"]:
                    it.setForeground(QColor("#BE123C"))
                if c == 1 and st["avg"] is not None and st["avg"] > netwatch.WARN_MS:
                    it.setForeground(QColor("#B45309"))
                self.t_q.setItem(i, c, it)
        if worst:
            self.worst.setText(T("أبطأ الأوقات: ") + "  ·  ".join("%s %s (%s)" % (h, tm, T("انقطاع") if v is None else "%.0f ms" % v) for h, tm, v in worst[:8]))
        else:
            self.worst.setText(T("لا يوجد بطء ولا انقطاع في هذا اليوم") if ser else "")

    def refresh(self):
        self.load_quality()
        if self.rep is None and not self._busy:
            QTimer.singleShot(300, self.scan_net)

    def _busy_on(self, on):
        self._busy = on; self.prog.setVisible(on)
        for b in (self.b_net, self.b_sql, self.b_fix):
            b.setEnabled(not on)

    # ---------------------------------------------------------------- الشبكة
    def scan_net(self):
        if self._busy:
            return
        self._busy_on(True); self.k_score.put("…", "جارٍ الفحص")
        deep = self.deep.isChecked()
        run_bg(self, lambda: netdiag.run(self.repo.db, self.conn_file, self.role, deep), self._net_done)

    def _net_done(self, rep, err):
        self._busy_on(False)
        if err:
            self.k_score.put("✗", str(err)[:80], "bad"); return
        self.show_net(rep)

    def show_net(self, rep):
        self.rep = rep
        sc = rep.get("score", 0); lvl = "ok" if sc >= 85 else ("warn" if sc >= 60 else "bad")
        self.k_score.put("%d%%" % sc, "ممتازة" if sc >= 85 else ("مقبولة" if sc >= 60 else "ضعيفة"), lvl)
        t = rep.get("tcp")
        if t:
            l, w = netdiag.grade_latency(t["avg"])
            self.k_lat.put("—" if t["avg"] is None else "%.1f ms" % t["avg"], "%s · أقل %s / أعلى %s ms" % (w, t["min"] if t["min"] is not None else "—", t["max"] if t["max"] is not None else "—"), l)
            lv = "ok" if t["loss"] == 0 and (t["jitter"] or 0) <= 5 else ("bad" if t["loss"] >= 20 else "warn")
            self.k_stab.put("%.0f%% فقد" % t["loss"], "تذبذب %s ms · %d قياس" % (t["jitter"] if t["jitter"] is not None else "—", t["n"]), lv)
        else:
            self.k_lat.put("محلي", "القاعدة على هذا الجهاز", "ok"); self.k_stab.put("✓", "لا يوجد شبكة بين البرنامج والقاعدة", "ok")
        sp = rep.get("speed")
        l, w = netdiag.grade_speed(sp)
        self.k_speed.put("—" if sp is None else "%.1f MB/s" % sp, "—" if sp is None else "%s · %.0f Mbps" % (w, sp * 8), l)
        s = rep.get("sql") or {}
        l, w = netdiag.grade_latency(s.get("avg"))
        self.k_sql.put("—" if s.get("avg") is None else "%.1f ms" % s["avg"], w, l)
        devs = rep.get("devices", []); on = len([d for d in devs if d["online"]])
        self.k_dev.put("%d / %d" % (on, len(devs)), "متصل الآن / كل الأجهزة", "ok" if on else "warn")
        self.t_dev.setRowCount(0)
        for d in devs:
            i = self.t_dev.rowCount(); self.t_dev.insertRow(i)
            role = {"main": "سيرفر رئيسي", "branch": "فرعي", "single": "محلي"}.get(d["role"], d["role"])
            pg = d.get("ping")
            if d["me"]:
                lat, lv = T("هذا الجهاز"), "info"
            elif pg and pg["avg"] is not None:
                lv, w = netdiag.grade_latency(pg["avg"]); lat = "%.1f ms (%s)" % (pg["avg"], T(w))
            elif d["online"]:
                lat, lv = T("لا يرد على ping"), "warn"
            else:
                lat, lv = "—", "info"
            vals = [d["host"] + ("  ★" if d["me"] else ""), T(role), d["site"] or "—", d["ip"] or "—", None, lat, d["last_seen"], d["user"] or "—"]
            for c, val in enumerate(vals):
                if c == 4:
                    txt, fg, bg = (("● متصل", "#047857", "#DCFCE7") if d["online"] else ("○ غير متصل", "#64748B", "#F1F5F9"))
                    self.t_dev.setCellWidget(i, c, _chip(txt, fg, bg)); continue
                it = QTableWidgetItem(str(val))
                if c == 5 and lv in ("warn", "bad"):
                    it.setForeground(QColor(COL[lv]))
                self.t_dev.setItem(i, c, it)
        self.adv.setText("<br>".join("• " + T(a) for a in rep.get("advice", [])))

    # ---------------------------------------------------------------- SQL
    def scan_sql(self):
        if self._busy:
            return
        self._busy_on(True); self.log_box.setText(T("جارٍ فحص القاعدة… (الفحص لا يغيّر أي شيء)"))
        deep = self.deep.isChecked(); svc = health.sql_service_state if self.role == "main" else None
        run_bg(self, lambda: sqldoctor.check(self.repo.db, deep, service_fn=svc), self._sql_done)

    def _sql_done(self, res, err):
        self._busy_on(False)
        if err:
            res = [{"key": "err", "group": "", "title": "الفحص", "status": health.BAD, "detail": str(err)[:200], "fix": ""}]
        self.show_sql(res or [])

    def show_sql(self, res):
        self.sql_res = res; self.t_sql.setRowCount(0); grp = None
        for r in res:
            if r["group"] != grp:
                grp = r["group"]; i = self.t_sql.rowCount(); self.t_sql.insertRow(i)
                it = QTableWidgetItem("  " + T(grp)); f = it.font(); f.setBold(True); it.setFont(f)
                it.setBackground(QColor(theme.c("#EEF2FF"))); self.t_sql.setItem(i, 0, it); self.t_sql.setSpan(i, 0, 1, 3)
            i = self.t_sql.rowCount(); self.t_sql.insertRow(i)
            self.t_sql.setItem(i, 0, QTableWidgetItem(T(r["title"])))
            text, fg, bg = STATUS_UI[r["status"]]; self.t_sql.setCellWidget(i, 1, _chip(text, fg, bg))
            self.t_sql.setItem(i, 2, QTableWidgetItem(T(r["detail"]) + (("   " + T("(يمكن إصلاحه)")) if r.get("fix") and r["status"] in (health.WARN, health.BAD) else "")))
        n = len(sqldoctor.fix_keys(res))
        self.log_box.setText(T("القاعدة سليمة وسريعة") if not n else T("%d مشكلة قابلة للإصلاح، اضغط «إصلاح وتسريع» من السيرفر الرئيسي") % n)

    def fix(self):
        if self._busy or not self.need("dbsettings"):
            return
        if self.role != "main":
            return say(self, "الإصلاح يتم من جهاز السيرفر الرئيسي فقط (حتى لا تتعارض الأجهزة).", True, "الإصلاح")
        if not self.sql_res:
            return say(self, "اضغط «فحص قاعدة SQL Server» أولاً.", True, "الإصلاح")
        keys = sqldoctor.fix_keys(self.sql_res) + ["indexes", "stats"]
        msg = "سيتم إصلاح وتسريع القاعدة بدون حذف أي بيانات (نسخة احتياطية تلقائية قبل أي إصلاح للملفات)."
        if "repair" in keys or "options" in keys:
            msg += "\nالأجهزة الفرعية قد تنفصل ثوانٍ قليلة ثم ترجع تلقائياً."
        if not ask(self, msg + "\nمتابعة؟"):
            return

        def bk():
            from .. import backup
            if not backup.auto_backup(self.repo, int(self.repo.num_setting("backup_keep", 10))):
                raise RuntimeError("لا توجد كلمة سر للنسخ الاحتياطي")
        self._busy_on(True)
        run_bg(self, lambda: sqldoctor.repair(self.repo.db, keys, bk), self._fixed)

    def _fixed(self, out, err):
        self._busy_on(False)
        if err:
            return say(self, "تعذّر الإصلاح: %s" % err, True, "الإصلاح")
        self.log("إصلاح وتسريع SQL: %s" % "، ".join(t for t, _ in out))
        self.log_box.setText(T("آخر إصلاح: ") + " · ".join("%s (%s)" % (T(t), T(r)) for t, r in out))
        QTimer.singleShot(400, self.scan_sql)
