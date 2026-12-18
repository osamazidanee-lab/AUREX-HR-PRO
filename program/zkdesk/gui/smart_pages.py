# -*- coding: utf-8 -*-
"""100.22.0 — المزايا الذكية: «التحليلات التنبؤية»، «الجدول الذكي»، «اسأل AUREX»."""
from datetime import date, timedelta

from PySide6.QtCore import QRectF, Qt
from PySide6.QtGui import QColor, QFont, QPainter
from PySide6.QtWidgets import (QComboBox, QDateEdit, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QPushButton,
                               QSpinBox, QTableWidgetItem, QWidget)

from .. import analytics, assistant, roster
from ..i18n import T, get_lang
from .extra_pages import BarChart
from .netdiag_page import _Kpi, _table
from .pages import Page, ask, icon_btn, run_bg, say, table_fields
from .syscenter import _card, _chip

DAYS7 = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]


class HeatMap(QWidget):
    """خريطة حرارية: أيام الأسبوع × ساعات البصمة المتأخرة."""
    def __init__(self):
        super().__init__(); self.data = {}; self.setMinimumHeight(250); self.setLayoutDirection(Qt.LeftToRight)

    def set_data(self, d):
        self.data = d or {}; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QColor("#E2E8F0")); p.setBrush(QColor("#FFFFFF")); p.drawRoundedRect(r, 14, 14)
        hours = list(range(6, 13)); order = [5, 6, 0, 1, 2, 3, 4]               # السبت ← الجمعة
        top = max(self.data.values() or [1]) or 1
        lw, th = 82, 26; cw = (r.width() - lw - 20) / len(hours); ch = (r.height() - th - 16) / 7
        f = QFont(self.font()); f.setPointSizeF(8.5); p.setFont(f)
        for j, h in enumerate(hours):
            p.setPen(QColor("#475569")); p.drawText(QRectF(r.x() + 10 + j * cw, r.y() + 6, cw, 18), Qt.AlignCenter, "%02d:00" % h)
        for i, wd in enumerate(order):
            y = r.y() + th + i * ch
            p.setPen(QColor("#0F172A")); p.drawText(QRectF(r.right() - lw, y, lw - 10, ch), Qt.AlignVCenter | Qt.AlignRight, T(DAYS7[wd]))
            for j, h in enumerate(hours):
                v = self.data.get("%d:%d" % (wd, h), 0); a = v / top
                c = QColor(int(254 - 64 * a), int(243 - 200 * a), int(199 - 160 * a)) if v else QColor("#F8FAFC")
                p.setPen(Qt.NoPen); p.setBrush(c); p.drawRoundedRect(QRectF(r.x() + 12 + j * cw, y + 3, cw - 4, ch - 6), 6, 6)
                if v:
                    p.setPen(QColor("#FFFFFF" if a > .55 else "#7C2D12")); p.drawText(QRectF(r.x() + 12 + j * cw, y + 3, cw - 4, ch - 6), Qt.AlignCenter, str(v))
        p.end()


def _fill(t, rows):
    # 100.39.1: أعمدة «على قد المحتوى» كانت تنحسب من جديد مع كل خلية (1100 خلية = ~0.7 ثانية تعليق) — منوقفها لحد ما نخلص
    from PySide6.QtWidgets import QHeaderView
    h = t.horizontalHeader()
    auto = [j for j in range(t.columnCount()) if h.sectionResizeMode(j) == QHeaderView.ResizeToContents]
    for j in auto:
        h.setSectionResizeMode(j, QHeaderView.Interactive)
    t.setUpdatesEnabled(False)
    try:
        t.setRowCount(len(rows))
        for i, row in enumerate(rows):
            for j, v in enumerate(row):
                it = QTableWidgetItem(str(v)); it.setTextAlignment(Qt.AlignCenter); t.setItem(i, j, it)
    finally:
        for j in auto:
            h.setSectionResizeMode(j, QHeaderView.ResizeToContents)
        t.setUpdatesEnabled(True)


# ============================================================ التحليلات التنبؤية
class PredictPage(Page):
    INIT_LOADS = True          # 100.39.1: البنّاء بيبلّش التحميل بالخلفية — أول فتح ما بيعيده (انظر MainWindow.open)
    def __init__(self, repo, lc):
        super().__init__(repo, lc, "التحليلات التنبؤية", "توقّع الإضافي وتكلفته، أوقات التأخير، والموظفين بخطر الاستقالة: من بيانات البصمة نفسها")
        h = QHBoxLayout()
        self.month = QComboBox()
        d = date.today().replace(day=1)
        for k in range(12):
            self.month.addItem(analytics.prev_month(d.strftime("%Y-%m"), k))
        self.month.currentIndexChanged.connect(self.refresh)
        h.addWidget(QLabel(T("الشهر:"))); h.addWidget(self.month); h.addStretch()
        self.gen = QLabel(""); self.gen.setObjectName("hint"); h.addWidget(self.gen)
        h.addWidget(icon_btn("تحديث", self.refresh, "refresh", "", "")); self.v.addLayout(h)
        k = QHBoxLayout()
        self.k_comp = _Kpi("نسبة الالتزام", ""); self.k_ot = _Kpi("الإضافي حتى الآن", ""); self.k_fc = _Kpi("توقّع آخر الشهر", "")
        self.k_risk = _Kpi("بخطر الاستقالة", "")
        for w in (self.k_comp, self.k_ot, self.k_fc, self.k_risk):
            k.addWidget(w)
        self.v.addLayout(k)
        g = QGridLayout(); g.setSpacing(12)
        hc, hcv = _card("متى يكثر التأخير؟", "عدد البصمات المتأخرة حسب اليوم والساعة")
        self.heat = HeatMap(); hcv.addWidget(self.heat); g.addWidget(hc, 0, 0)
        fc, fcv = _card("الإضافي: الأشهر الماضية والتوقّع", "آخر 5 أشهر + الشهر الحالي متوقّعاً + 3 أشهر قادمة")
        self.bars = BarChart(T("تكلفة الإضافي"), "#B45309"); self.bars.setLayoutDirection(Qt.LeftToRight); fcv.addWidget(self.bars); g.addWidget(fc, 0, 1)
        lc_, lcv = _card("الأكثر تأخيراً", "")
        self.t_late = _table(["الموظف", "مرات", "ساعات", "التكلفة التقريبية"], 0); lcv.addWidget(self.t_late); g.addWidget(lc_, 1, 0)
        rc, rcv = _card("موظفون بخطر الاستقالة", "مؤشرات: ارتفاع الغياب والتأخير عن عادته، إنذارات، توقف الإضافي، أقدمية قصيرة")
        self.t_risk = _table(["الموظف", "الخطر", "الأسباب"], 2); rcv.addWidget(self.t_risk); g.addWidget(rc, 1, 1)
        self.v.addLayout(g)
        self.refresh()

    def refresh(self):
        m = self.month.currentText()
        self.gen.setText(T("…جاري الحساب"))
        run_bg(self, lambda: analytics.build(self.repo, m), self._show)

    def _show(self, a, err):
        if err or not a:
            self.gen.setText(T("تعذّر الحساب: %s") % err); return
        cur = self.repo.setting("currency_symbol", "") or "₪"
        from .. import fieldperms as FP
        from .pages import page_levels
        lv = page_levels(self); otl = FP.level(lv, "ot_pay")      # 100.41.0: تكلفة الإضافي/التأخير = حقل «أجر الإضافي»
        money = lambda txt: FP.agg(lv, "ot_pay", txt, "—")
        prev = a["compliance_prev"]
        diff = (T("%+.1f عن الشهر الماضي") % (a["compliance"] - prev)) if prev is not None else ""
        self.k_comp.put("%.1f%%" % a["compliance"], diff, "ok" if a["compliance"] >= 90 else "warn" if a["compliance"] >= 75 else "bad")
        self.k_ot.put(T("%.0f س") % a["ot_hours"], money("%s %s" % ("{:,.0f}".format(a["ot_cost"]), cur)) if otl > FP.HIDDEN else "")
        f = a["forecast"]
        self.k_fc.put(money("{:,.0f} {}".format(f["end_cost"], cur)), T("%.0f ساعة · الاتجاه %+.0f%%") % (f["end_hours"], f.get("trend_pct", 0)), "warn" if f.get("trend_pct", 0) > 15 else "info")
        hi = [r for r in a["risk"] if r["score"] >= 60]
        self.k_risk.put(str(len(a["risk"])), T("%d بخطر عالٍ") % len(hi), "bad" if hi else "ok")
        self.heat.set_data(a["heatmap"])
        bars = [(h["month"][2:], round(h["ot_cost"])) for h in sorted(a["history"], key=lambda h: h["month"])]
        bars.append((T("الحالي*"), round(f["end_cost"])))
        bars += [(T("+%d") % (i + 1), round(x)) for i, x in enumerate(f["next"])]
        self.bars.set_data(bars if otl >= FP.VIEW else [])
        _fill(self.t_late, [(r["name"], r["late_n"], "%.1f" % (r["late_min"] / 60.0), "{:,.0f}".format(r.get("late_cost", 0))) for r in a["top_late"]])
        table_fields(self, self.t_late, {3: "ot_pay"})
        _fill(self.t_risk, [(r["name"], "%s %d%%" % (T("متوسطة" if r["level"] == "متوسط" else r["level"]), r["score"]), (", " if get_lang() == "en" else "، ").join(T(x) for x in r["why"])) for r in a["risk"]])
        self.gen.setText(T("آخر حساب: %s") % a["generated"])


# ============================================================ الجدول الذكي
class RosterPage(Page):
    MARK = {0: ("راحة", "#F1F5F9", "#64748B"), "leave": ("إجازة", "#DCFCE7", "#047857"), "holiday": ("عطلة", "#FEF3C7", "#B45309")}
    PAL = ["#DBEAFE", "#EDE9FE", "#FCE7F3", "#E0F2FE", "#FFEDD5", "#ECFCCB"]

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "توزيع الورديات تلقائياً للورديات", "توزيع تلقائي لأسبوع كامل يحترم الحد الأدنى لكل وردية والإجازات والراحة بين الورديات والعدالة")
        self.plan = None
        top = QHBoxLayout()
        self.day = QDateEdit(date.today() + timedelta(days=7)); self.day.setCalendarPopup(True); self.day.setDisplayFormat("yyyy-MM-dd")
        self.day.setLayoutDirection(Qt.LeftToRight)
        top.addWidget(QLabel(T("أسبوع يبدأ قرب:"))); top.addWidget(self.day)
        self.rest = QSpinBox(); self.rest.setRange(0, 3); self.rest.setValue(1); top.addWidget(QLabel(T("أيام راحة:"))); top.addWidget(self.rest)
        top.addStretch()
        top.addWidget(icon_btn("توزيع تلقائي", self.generate, "cycle", "", ""))
        self.apply_b = icon_btn("اعتماد الجدول", self.apply, "check", "", ""); self.apply_b.setEnabled(False); top.addWidget(self.apply_b)
        top.addWidget(icon_btn("مسح الأسبوع", self.clear, "trash", "", ""))
        self.v.addLayout(top)
        mc, mcv = _card("الحد الأدنى من الموظفين لكل وردية", "اتركه 0 لوردية لا يلزمها عدد معيّن")
        self.mins = {}; mh = QHBoxLayout()
        saved = {}
        try:
            import json
            saved = json.loads(repo.setting("roster_min", "{}") or "{}")
        except ValueError:
            pass
        for s in repo.shifts():
            if not s.get("active", 1):
                continue
            sp = QSpinBox(); sp.setRange(0, 500); sp.setValue(int(saved.get(str(s["id"]), 0)))
            mh.addWidget(QLabel("%s (\u200e%s–%s\u200e)" % (s["name"], s.get("start_t", ""), s.get("end_t", "")))); mh.addWidget(sp); mh.addSpacing(14)
            self.mins[s["id"]] = sp
        mh.addStretch(); mcv.addLayout(mh); self.v.addWidget(mc)
        self.warn = QLabel(""); self.warn.setWordWrap(True); self.warn.setStyleSheet("color:#B45309;font-weight:800"); self.v.addWidget(self.warn)
        from PySide6.QtWidgets import QHeaderView
        self.grid = _table(["الموظف"] + ["—"] * 7, 1); self.grid.setMinimumHeight(360); self.v.addWidget(self.grid, 1)
        for i in range(8):
            self.grid.horizontalHeader().setSectionResizeMode(i, QHeaderView.ResizeToContents if i == 0 else QHeaderView.Stretch)
        self.foot = QLabel(""); self.foot.setObjectName("hint"); self.v.addWidget(self.foot)
        self.show_saved()

    def _week(self):
        return roster.week_days(self.day.date().toPython())

    def _colors(self):
        return {sid: self.PAL[i % len(self.PAL)] for i, sid in enumerate(sorted(s["id"] for s in self.repo.shifts()))}

    def _render(self, names, grid, days, shift_names):
        cols = self._colors()
        self.grid.setHorizontalHeaderLabels([T("الموظف")] + ["%s\n%s" % (T(DAYS7[date.fromisoformat(d).weekday()]), d[5:]) for d in days])
        rows = sorted(grid.items(), key=lambda kv: names.get(kv[0], ""))
        self.grid.setRowCount(len(rows))
        for i, (eid, g) in enumerate(rows):
            it = QTableWidgetItem(names.get(eid, str(eid))); self.grid.setItem(i, 0, it)
            for j, d in enumerate(days):
                v = g.get(d)
                if v in self.MARK:
                    txt, bg, fg = self.MARK[v]
                elif v:
                    txt, bg, fg = shift_names.get(v, "?"), cols.get(v, "#E2E8F0"), "#0F172A"
                else:
                    txt, bg, fg = "—", "#FFFFFF", "#94A3B8"
                c = QTableWidgetItem(T(txt)); c.setTextAlignment(Qt.AlignCenter); c.setBackground(QColor(bg)); c.setForeground(QColor(fg))
                self.grid.setItem(i, j + 1, c)

    def show_saved(self):
        days = [d.isoformat() for d in self._week()]
        rm = self.repo.roster_map(days[0], days[-1])
        names = {e["id"]: e.get("name_ar") or e.get("name", "") for e in self.repo.emp_brief()}     # 100.39.1
        sh = {s["id"]: s["name"] for s in self.repo.shifts()}
        self._render(names, {eid: rm.get(eid, {}) for eid in names}, days, sh)
        self.foot.setText(T("الجدول المعتمد لهذا الأسبوع: %d خانة. اضغط «توزيع تلقائي» لاقتراح جدول جديد.") % sum(len(v) for v in rm.values()))

    def generate(self):
        import json
        mins = {k: sp.value() for k, sp in self.mins.items()}
        self.repo.set_setting("roster_min", json.dumps({str(k): v for k, v in mins.items()}))
        try:
            self.plan = roster.generate(self.repo, self.day.date().toPython(), mins, self.rest.value())
        except Exception as e:
            return say(self, str(e), True, "توزيع الورديات تلقائياً")
        self._render(self.plan["names"], self.plan["grid"], self.plan["days"], self.plan["shifts"])
        ok = not self.plan["warnings"]
        self.warn.setStyleSheet("color:%s;font-weight:800" % ("#047857" if ok else "#B45309"))
        self.warn.setText(T("✓ كل الورديات مغطّاة بالحد الأدنى") if ok else "\n".join(self.plan["warnings"]))
        self.apply_b.setEnabled(True)
        self.foot.setText(T("هذا اقتراح: راجعه ثم اضغط «اعتماد الجدول». الحضور والتأخير والرواتب ستُحسب حسبه."))

    def apply(self):
        """100.39.1: الاعتماد بخيط خلفي (الزر معطّل ورسالة «جاري الاعتماد») — كان يجمّد الشاشة دقائق على سيرفر بعيد."""
        if not self.plan or getattr(self, "_applying", False):
            return
        plan = self.plan
        self._applying = True; self.apply_b.setEnabled(False)
        self.foot.setText("⏳ " + T("جاري اعتماد الجدول وحفظه… لحظات"))

        def work():
            return roster.apply(self.repo, plan)

        def done(n, err):
            self._applying = False
            if err is not None:
                self.apply_b.setEnabled(self.plan is not None)
                self.foot.setText("")
                if isinstance(err, ValueError):
                    return say(self, str(err), True, "توزيع الورديات تلقائياً")
                return say(self, T("تعذّر حفظ الجدول: %s") % str(err)[:200], True, "توزيع الورديات تلقائياً")
            try:
                self.repo.audit(getattr(self.repo, "user", "") or "", "اعتماد جدول أسبوع %s (%d خانة)" % (plan["days"][0], n))
            except Exception:
                pass
            self.plan = None; self.apply_b.setEnabled(False); self.warn.setText("")
            say(self, T("تم اعتماد الجدول ✓"), False, "توزيع الورديات تلقائياً"); self.show_saved()
        run_bg(self, work, done)

    def clear(self):
        days = [d.isoformat() for d in self._week()]
        if ask(self, T("مسح جدول الأسبوع %s؟ يرجع كل موظف لورديته المعتادة.") % days[0]):   # ask بتاخد النص بس (كان الزر يطلع خطأ دايماً)
            try:
                self.repo.clear_roster(days[0], days[-1])
            except ValueError as ex:
                return say(self, str(ex), True, "توزيع الورديات تلقائياً")
            self.show_saved()


# ============================================================ اسأل AUREX
class AskPage(Page):
    def __init__(self, repo, lc, can_money=True):
        super().__init__(repo, lc, "اسأل AUREX", "اسأل بالعربي العادي عن الدوام والموظفين والإضافي، يقرأ فقط ولا يعدّل شيئاً")
        self.can_money = can_money
        from PySide6.QtWidgets import QTextBrowser
        self.log = QTextBrowser(); self.log.setMinimumHeight(330); self.log.setLayoutDirection(Qt.RightToLeft)
        self.log.setStyleSheet("QTextBrowser{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #0B1530,stop:1 #172554);color:#F8FAFC;border-radius:16px;padding:10px;font-size:14px;border:1px solid #C9A227}")
        self._msgs = []
        self.v.addWidget(self.log, 1)
        chips = QGridLayout()
        for i, q in enumerate(assistant.EXAMPLES):
            b = QPushButton(T(q)); b.setCursor(Qt.PointingHandCursor)
            b.setStyleSheet("QPushButton{background:#FEF3C7;color:#78350F;border:1px solid #F59E0B;border-radius:14px;padding:6px 12px;font-weight:800}")
            b.clicked.connect(lambda _=False, q=q: self.send(q)); chips.addWidget(b, i // 4, i % 4)
        self.v.addLayout(chips)
        h = QHBoxLayout()
        self.inp = QLineEdit(); self.inp.setPlaceholderText(T("اكتب سؤالك… مثلاً: من أكثر 3 موظفين تأخراً هذا الشهر؟")); self.inp.returnPressed.connect(lambda: self.send(self.inp.text()))
        h.addWidget(self.inp, 1); h.addWidget(icon_btn("إرسال", lambda: self.send(self.inp.text()), "upload", "", "")); self.v.addLayout(h)
        kc, kcv = _card("الذكاء الاصطناعي (اختياري)", "بدون مفتاح: يجيب على الأسئلة الشائعة محلياً مجاناً. مع مفتاح Claude: يجيب على أي سؤال، يُرسل ملخص أرقام فقط بلا هويات ولا هواتف، ولكل سؤال تكلفة بسيطة من حساب المفتاح.")
        kh = QHBoxLayout()
        self.key = QLineEdit(); self.key.setEchoMode(QLineEdit.Password); self.key.setPlaceholderText("sk-ant-…")
        self.state = _chip("مفعّل" if self._key() else "محلي فقط", "#047857" if self._key() else "#334155", "#DCFCE7" if self._key() else "#F1F5F9")
        kh.addWidget(self.key, 1); kh.addWidget(icon_btn("حفظ المفتاح", self.save_key, "check", "", "")); kh.addWidget(icon_btn("حذف", self.del_key, "trash", "", "")); kh.addWidget(self.state)
        kcv.addLayout(kh); self.v.addWidget(kc)
        self._add("bot", T("اسأل عن الحضور اليوم، المتأخرين، الإضافي وتوقّعه، أو من بخطر الاستقالة."))

    def _add(self, who, text):
        self._msgs.append((who, text)); self._render()

    def _render(self):
        import html
        out = []
        for who, text in self._msgs[-40:]:
            body = html.escape(text).replace("\n", "<br>")
            if who == "me":
                out.append('<table width="100%%" cellspacing="4"><tr><td align="left"><table cellpadding="9"><tr><td bgcolor="#C9A227" style="color:#1E1B0B;font-weight:700">🧑‍💼 %s</td></tr></table></td></tr></table>' % body)
            else:
                out.append('<table width="100%%" cellspacing="4"><tr><td align="right"><table cellpadding="11"><tr><td bgcolor="#1E3A8A" style="color:#F8FAFC">%s</td></tr></table></td></tr></table>' % body)
        self.log.setHtml('<div dir="rtl" style="font-size:14px">%s</div>' % "".join(out))
        self.log.verticalScrollBar().setValue(self.log.verticalScrollBar().maximum())

    def _key(self):
        try:
            return self.repo.secret("ai_key") or ""
        except Exception:
            return ""

    def save_key(self):
        k = self.key.text().strip()
        if not k:
            return
        self.repo.set_secret("ai_key", k); self.key.clear()
        self.state.setText(T("مفعّل")); say(self, T("تم حفظ المفتاح مشفّراً ✓"), False, "اسأل AUREX")

    def del_key(self):
        self.repo.set_secret("ai_key", ""); self.state.setText(T("محلي فقط"))

    def send(self, q):
        q = (q or "").strip()
        if not q:
            return
        self.inp.clear(); self._add("me", q); self._add("wait", "⏳ …")
        key = self._key()
        from .pages import page_levels
        lv = page_levels(self)                                  # 100.41.0: الأجوبة حسب درجات حقول المستخدم
        run_bg(self, lambda: assistant.ask(self.repo, q, self.can_money, key, lv=lv if lv is not None else {}), self._answer)

    def _answer(self, r, err):
        if self._msgs and self._msgs[-1][0] == "wait":
            self._msgs.pop()
        ans = (r or {}).get("text") if not err else T("حدث خطأ: %s") % err
        tag = {"ai": "✨ ", "local": "🤖 "}.get((r or {}).get("source"), "💡 ")
        self._add("bot", tag + ans)


# ============================================================ التوقيع الإلكتروني
class ESignPage(Page):
    ST = {"pending": ("بانتظار التوقيع", "#B45309", "#FEF3C7"), "signed": ("موقّع ✓", "#047857", "#DCFCE7"), "rejected": ("مرفوض", "#BE123C", "#FFE4E6")}

    def __init__(self, repo, lc):
        from PySide6.QtWidgets import QListWidget, QAbstractItemView
        super().__init__(repo, lc, "التوقيع الإلكتروني", "أرسل عقداً أو إنذاراً أو استلام عهدة، الموظف يوقّع من تطبيق البصمة، ويُحفظ التوقيع ببصمة تمنع التلاعب")
        from .. import esign
        self.esign = esign
        g = QHBoxLayout()
        sc, scv = _card("مستند جديد", "")
        self.title_e = QLineEdit(); self.title_e.setPlaceholderText(T("عنوان المستند")); scv.addWidget(self.title_e)
        self.kind = QComboBox()
        for k, v in esign.KINDS.items():
            self.kind.addItem(T(v), k)
        scv.addWidget(self.kind)
        self.body = QPlainTextEdit(); self.body.setPlaceholderText(T("نص المستند كما سيقرؤه الموظف…")); self.body.setMinimumHeight(160); scv.addWidget(self.body)
        g.addWidget(sc, 3)
        ec, ecv = _card("الموظفون", "اختر واحداً أو أكثر")
        self.emps = QListWidget(); self.emps.setSelectionMode(QAbstractItemView.MultiSelection)
        from PySide6.QtWidgets import QListWidgetItem
        for e in repo.emp_brief():               # 100.39.1
            it = QListWidgetItem("%s — %s" % (e.get("code", ""), e.get("name_ar") or e.get("name", ""))); it.setData(Qt.UserRole, e["id"]); self.emps.addItem(it)
        ecv.addWidget(self.emps); ecv.addWidget(icon_btn("إرسال للتوقيع", self.send, "upload", "", ""))
        g.addWidget(ec, 2); self.v.addLayout(g)
        lc_, lcv = _card("المستندات المرسلة", "«سليم» = لم يُعدّل النص أو التوقيع بعد التوقيع")
        self.t = _table(["#", "الموظف", "المستند", "النوع", "أُرسل", "الحالة", "وقت التوقيع", "التحقق"], 2); self.t.setMinimumHeight(240)
        lcv.addWidget(self.t); self.v.addWidget(lc_, 1)
        self.refresh()

    def send(self):
        ids = [it.data(Qt.UserRole) for it in self.emps.selectedItems()]
        if not ids:
            return say(self, T("اختر موظفاً واحداً على الأقل"), True, "التوقيع الإلكتروني")
        try:
            self.esign.send(self.repo, ids, self.title_e.text(), self.body.toPlainText(), self.kind.currentData(), getattr(self.repo, "user", "") or "")
        except ValueError as e:
            return say(self, T(str(e)), True, "التوقيع الإلكتروني")
        self.title_e.clear(); self.body.clear(); self.emps.clearSelection()
        say(self, T("أُرسل لـ %d موظف، يظهر عندهم في تطبيق البصمة") % len(ids), False, "التوقيع الإلكتروني"); self.refresh()

    def refresh(self):
        rows = self.esign.listing(self.repo)
        self.t.setRowCount(len(rows))
        for i, r in enumerate(rows):
            st = self.ST.get(r["status"], (r["status"], "#334155", "#F1F5F9"))
            vals = [r["id"], r["name"], r["title"], T(self.esign.KINDS.get(r["kind"], "")), r["created"], T(st[0]), r.get("signed_at") or "—",
                    {True: T("سليم ✔"), False: T("معدّل!"), None: "—"}[r["valid"]]]
            for j, v in enumerate(vals):
                it = QTableWidgetItem(str(v)); it.setTextAlignment(Qt.AlignCenter)
                if j == 5:
                    it.setForeground(QColor(st[1])); it.setBackground(QColor(st[2]))
                if j == 7 and r["valid"] is False:
                    it.setForeground(QColor("#BE123C"))
                self.t.setItem(i, j, it)
