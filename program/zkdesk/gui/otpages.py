"""100.38.0: صفحة «اعتماد الإضافي» وصفحة «الانضباط الشهري»."""
from datetime import date
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QCheckBox, QComboBox, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QWidget
from .. import attendance as A, discipline, otreq
from ..i18n import T
from .pages import Page, ask, debounce, export_table, fill, fill_progressive, hero_stat, icon_btn, make_table, run_bg, say, two_line

ST_COLOR = {"pending": "#B45309", "none": "#7C3AED", "approved": "#15803D", "rejected": "#B91C1C"}
ST_AR = {"none": "عُمل دون طلب", **otreq.STATUS_AR}


def _months(back=12, ahead=1):
    d = date.today().replace(day=1)
    y, m = d.year, d.month
    out = []
    for k in range(-ahead, back + 1):
        mm = m - k; yy = y
        while mm < 1:
            mm += 12; yy -= 1
        while mm > 12:
            mm -= 12; yy += 1
        out.append("%04d-%02d" % (yy, mm))
    return out


def _month_combo():
    c = QComboBox(); c.setMinimumHeight(36); c.setLayoutDirection(Qt.LeftToRight)
    cur = date.today().strftime("%Y-%m")
    for m in _months():
        c.addItem(m, m)
    c.setCurrentIndex(max(0, c.findData(cur)))
    return c


def _fmt_h(h):
    return ("%.2f" % float(h or 0)).rstrip("0").rstrip(".") if h else "—"


class OvertimePage(Page):
    H = ["الموظف", "اليوم", "إضافي البصمة", "الساعات المطلوبة", "المعتمد", "الحالة", "ملاحظة"]

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "اعتماد الإضافي", "لا يُحتسب الإضافي في الراتب إلا بعد اعتماده: طلبات الموظفين والإضافي المنفَّذ دون طلب")
        from . import uikit
        self.h_pend, self.h_none, self.h_appr, self.h_wait = (hero_stat(self, "طلبات بانتظارك"), hero_stat(self, "إضافي بدون طلب"),
                                                              hero_stat(self, "ساعات معتمدة"), hero_stat(self, "ساعات بانتظار الاعتماد"))
        from .app import FlowLayout
        bar = uikit.panel(); top_w = QWidget(); top = FlowLayout(top_w, hspacing=8, vspacing=6)
        self.on = QCheckBox(T("يحتاج الإضافي إلى اعتماد قبل احتسابه في الراتب"))
        self.on.setChecked(otreq.enabled(repo)); self.on.setStyleSheet("font-weight:800")
        self.on.toggled.connect(self._toggle)
        top.addWidget(self.on)
        self.month = _month_combo(); self.month.currentIndexChanged.connect(lambda *_: self.refresh())
        self.filt = QComboBox(); self.filt.setMinimumHeight(36)
        for k, t in (("open", "ما ينتظر قرارك"), ("all", "الكل"), ("approved", "المعتمد"), ("rejected", "المرفوض")):
            self.filt.addItem(T(t), k)
        self.filt.currentIndexChanged.connect(lambda *_: self.show_rows())
        self.q = QLineEdit(); self.q.setPlaceholderText(T("بحث بالاسم أو الرقم")); self.q.setMinimumHeight(36)
        debounce(self.q, self.show_rows, 250, lambda: len(self._all) < 400)       # 100.39.1: آلاف الأيام — كل حرف كان يعبّي الجدول من جديد
        for lab, w in (("الشهر", self.month), ("عرض", self.filt)):
            l_ = QLabel(T(lab)); l_.setStyleSheet("font-weight:800;color:#334155"); top.addWidget(l_); top.addWidget(w)
        top.addWidget(self.q)
        bar.body.addWidget(top_w)
        acts = QHBoxLayout()
        acts.addWidget(icon_btn("اعتماد المحدد", lambda: self.decide(True), "check", "#16A34A", "#15803D", perm="adjust", primary=True))
        acts.addWidget(icon_btn("اعتماد بعدد ساعات", self.decide_hours, "shift", "", "", perm="adjust"))
        acts.addWidget(icon_btn("رفض المحدد", lambda: self.decide(False), "ban", "#DC2626", "#B91C1C", perm="adjust"))
        acts.addStretch()
        acts.addWidget(icon_btn("تحديث", self.refresh, "refresh", "", ""))
        acts.addWidget(icon_btn("تصدير", self.export, "download", "", "", perm="export"))
        bar.body.addLayout(acts)
        self.v.addWidget(bar)
        self.state = QLabel(); self.state.setWordWrap(True); self.state.setObjectName("hint"); self.v.addWidget(self.state)
        p = uikit.panel("أيام الإضافي")
        self.t = make_table(self.H); p.body.addWidget(self.t, 1); self.v.addWidget(p, 1)
        self._all, self._shown = [], []
        self._state_text()

    def _state_text(self):
        if otreq.enabled(self.repo):
            self.state.setText(T("مفعّل: يُحتسب إضافي كل يوم في الراتب بقدر الساعات المعتمدة فقط. يطلب الموظف من صفحة الجوال أو تيليجرام (/overtime)، "
                                 "ويمكنك أيضاً اعتماد إضافي نُفّذ دون طلب. الشهر المقفل لا يتغيّر."))
        else:
            self.state.setText(T("غير مفعّل: يُحتسب الإضافي تلقائياً من البصمات كما في السابق. فعّل الخيار أعلاه عندما تريد اعتماد الإضافي قبل احتسابه."))

    def _toggle(self, v):
        if not self.can("adjust"):
            self.on.blockSignals(True); self.on.setChecked(not v); self.on.blockSignals(False)
            return say(self, T("ليس لديك صلاحية تغيير هذا الإعداد، اطلبها من مدير النظام."), True)
        if v and not ask(self, T("عند التفعيل، لن يُحتسب الإضافي غير المعتمد في الراتب بدءاً من الشهر الحالي، وتبقى الأشهر السابقة كما هي. هل تريد المتابعة؟")):
            self.on.blockSignals(True); self.on.setChecked(False); self.on.blockSignals(False)
            return
        otreq.set_enabled(self.repo, v, self.username)
        self._state_text(); self.refresh()

    def refresh(self):
        month = self.month.currentData() or date.today().strftime("%Y-%m")

        def done(res, err):
            if err:
                return say(self, T("تعذّر تحميل الإضافي: %s") % str(err)[:200], True)
            self._all = res
            self.show_rows()
        run_bg(self, lambda: otreq.board(self.repo, month), done)

    def show_rows(self):
        f = self.filt.currentData() or "open"
        q = self.q.text().strip().lower()
        rows = [r for r in self._all if (f == "all" or (f == "open" and r["status"] in ("pending", "none")) or r["status"] == f)
                and (not q or q in str(r["name"]).lower() or q in str(r["code"]).lower())]
        self._shown = rows
        cols = {k: QColor(c) for k, c in ST_COLOR.items()}

        def paint(i):
            it = self.t.item(i, 5)
            if it:
                it.setForeground(cols[rows[i]["status"]])
        fill_progressive(self.t, [(r["name"], r["day"], _fmt_h(r["worked"]), _fmt_h(r["asked"]), _fmt_h(r["approved"]), T(ST_AR[r["status"]]), r["note"] or "")
                                  for r in rows], row_cb=paint)
        al = self._all
        self.h_pend.big.setText(str(sum(1 for r in al if r["status"] == "pending")))
        self.h_none.big.setText(str(sum(1 for r in al if r["status"] == "none")))
        self.h_appr.big.setText(_fmt_h(sum(min(r["approved"], r["worked"]) if r["worked"] else 0 for r in al)).replace("—", "0"))   # 100.51.1: صفر ساعات = «0» مش «—»
        wait = sum(max(0.0, r["worked"] - r["approved"]) for r in al if r["status"] in ("pending", "none"))
        self.h_wait.big.setText(_fmt_h(wait) if wait else "0")

    def _picked(self):
        idx = sorted({i.row() for i in self.t.selectedIndexes()})
        return [self._shown[i] for i in idx if 0 <= i < len(self._shown)]

    def _apply(self, items, approve, hours=None):
        done, errs = 0, []
        for r in items:
            try:
                if r["status"] == "pending" and r["rid"]:
                    if otreq.decide(self.repo, r["rid"], approve, self.username, hours):
                        done += 1
                elif r["status"] == "approved" and approve and hours is not None:
                    otreq.set_day_hours(self.repo, r["emp_id"], r["day"], hours, self.username)   # 100.39.1: استبدال مش جمع
                    done += 1
                elif r["status"] == "none" or (approve and hours is not None):
                    otreq.approve_worked(self.repo, r["emp_id"], r["day"], hours if hours is not None else r["worked"], self.username, approve)
                    done += 1
            except ValueError as ex:
                errs.append("%s %s: %s" % (r["name"], r["day"], ex))
        if errs:
            say(self, "\n".join(errs[:8]), True)
        self.refresh()
        return done

    def decide(self, approve):
        if not self.need_act("approve"):
            return
        items = [r for r in self._picked() if r["status"] in ("pending", "none")]
        if not items:
            return say(self, T("اختر يوماً أو أكثر بانتظار القرار (بانتظار الاعتماد أو دون طلب)."), True)
        if not otreq.enabled(self.repo) and approve is not None:
            say(self, T("ملاحظة: اعتماد الإضافي غير مفعّل، فيُحتسب الإضافي تلقائياً حتى تفعيله. يُحفظ القرار ويُطبَّق على الأشهر من تاريخ التفعيل فصاعداً."))

        def done(res, err):                       # 100.39.1: دفعة وحدة بالخلفية بدل يوم يوم على خيط الواجهة
            if err:
                say(self, str(err), True)
            elif res[1]:
                say(self, "\n".join(res[1][:8]), True)
            self.refresh()
        run_bg(self, lambda: otreq.bulk(self.repo, items, approve, self.username), done)

    def decide_hours(self):
        if not self.need_act("approve"):
            return
        items = [r for r in self._picked() if r["status"] in ("pending", "none", "approved")]
        if len(items) != 1:
            return say(self, T("اختر يوماً واحداً فقط لتحديد عدد ساعاته."), True)
        r = items[0]
        dflt = r["asked"] or r["worked"] or 1.0
        h, ok = QInputDialog.getDouble(self, T("اعتماد بعدد ساعات"), T("كم ساعة إضافي تعتمد لـ %s يوم %s؟") % (r["name"], r["day"]),
                                       float(dflt), 0.25, otreq.MAX_HOURS, 2)
        if ok:
            self._apply([r], True, h)

    def export(self):
        rows = [(r["name"], r["day"], _fmt_h(r["worked"]), _fmt_h(r["asked"]), _fmt_h(r["approved"]), T(ST_AR[r["status"]]), r["note"] or "") for r in self._shown]
        export_table(self, "اعتماد الإضافي", self.H, rows, "overtime_%s" % (self.month.currentData() or ""))


class DisciplinePage(Page):
    H = ["الترتيب", "الموظف", "الرقم", "الدرجة", "التقدير", "أيام الدوام", "حضور", "غياب", "ناقصة", "تأخير (أيام)", "دقائق التأخير", "خروج مبكر (أيام)"]
    MEDALS = ("1", "2", "3")

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الانضباط الشهري", "درجة من 100 لكل موظف من الحضور والوصول بالوقت والانصراف، مع ترتيب وموظف الشهر")
        from . import uikit
        self.h_star, self.h_avg, self.h_top, self.h_low = (hero_stat(self, "موظف الشهر", "—"), hero_stat(self, "متوسط الدرجة", "—"),
                                                           hero_stat(self, "ممتاز (90+)"), hero_stat(self, "ضعيف (أقل من 60)"))
        bar = uikit.panel(); top = QHBoxLayout()
        self.month = _month_combo(); self.month.currentIndexChanged.connect(lambda *_: self.refresh())
        self.q = QLineEdit(); self.q.setPlaceholderText(T("بحث بالاسم أو الرقم")); self.q.setMinimumHeight(36)
        debounce(self.q, self.show_rows, 250, lambda: len(self._all) < 400)       # 100.39.1
        l_ = QLabel(T("الشهر")); l_.setStyleSheet("font-weight:800;color:#334155")
        top.addWidget(l_); top.addWidget(self.month); top.addWidget(self.q, 1)
        top.addWidget(icon_btn("تحديث", self.refresh, "refresh", "", ""))
        top.addWidget(icon_btn("تصدير", self.export, "download", "", "", perm="export"))
        bar.body.addLayout(top)
        self.star = QLabel(); self.star.setWordWrap(True); self.star.setTextFormat(Qt.RichText)
        self.star.setStyleSheet("font-size:15px;padding:6px 2px"); bar.body.addWidget(self.star)
        self.v.addWidget(bar)
        p = uikit.panel("الترتيب")
        self.t = make_table(self.H); p.body.addWidget(self.t, 1)
        self.t.setHorizontalHeaderLabels([two_line(T(h)) for h in self.H])     # 100.53.0: عناوين طويلة بسطرين بدل القصّ
        how = QLabel(T("<b>طريقة الاحتساب:</b> الحضور 50 نقطة (البصمة الناقصة بنصف يوم)، الوصول في الوقت 30 نقطة (كل ساعة تأخير في الشهر تُنقص نقطة حتى 10)، "
                       "والانصراف دون خروج مبكر 20 نقطة. لا تُحتسب العطل والراحة والإجازات المعتمدة. ويجب أن يكون موظف الشهر قد عمل نصف أيام الدوام على الأقل."))
        how.setWordWrap(True); how.setObjectName("hint"); p.body.addWidget(how)
        self.v.addWidget(p, 1)
        self._all, self._shown = [], []

    def refresh(self):
        month = self.month.currentData() or date.today().strftime("%Y-%m")

        def done(res, err):
            if err:
                return say(self, T("تعذّر حساب الانضباط: %s") % str(err)[:200], True)
            self._all = res
            self.show_rows()
        run_bg(self, lambda: discipline.ranking(A.month_all(self.repo, month)), done)

    def show_rows(self):
        q = self.q.text().strip().lower()
        rows = [i for i in self._all if not q or q in str(i["name"]).lower() or q in str(i["code"]).lower()]
        self._shown = rows
        fill(self.t, [self._cells(i) for i in rows])
        for n, i in enumerate(rows):
            it = self.t.item(n, 3)
            if it and i["score"] is not None:
                it.setForeground(QColor("#15803D" if i["score"] >= 80 else "#B45309" if i["score"] >= 60 else "#B91C1C"))
        best = discipline.employee_of_month(self._all)
        sm = discipline.summary(self._all)
        self.h_star.big.setText(best["name"] if best else "—")
        self.h_avg.big.setText(str(sm["avg"]) if sm["avg"] is not None else "—")
        self.h_top.big.setText(str(sm["grades"].get("ممتاز", 0))); self.h_low.big.setText(str(sm["grades"].get("ضعيف", 0)))
        if best:
            self.star.setText(T("<b>موظف الشهر: %s</b>، درجة %d من 100 (%s): حضر %d من %d يوم، وتأخر %d مرة، وانصرف مبكراً %d مرة.")
                              % (best["name"], best["score"], T(best["grade"]), best["present"], best["days"], best["late_days"], best["early_days"]))
        else:
            self.star.setText(T("لا توجد أيام دوام كافية هذا الشهر لاختيار موظف الشهر."))

    def _cells(self, i):
        rk = i["rank"]
        rk_t = (self.MEDALS[rk - 1] if rk and rk <= 3 else str(rk)) if rk else "—"
        return (rk_t, i["name"], i["code"], str(i["score"]) if i["score"] is not None else "—", T(i["grade"]), i["days"], i["present"],
                i["absent"], i["incomplete"], i["late_days"], i["late_min"], i["early_days"])

    def export(self):
        export_table(self, "الانضباط الشهري", self.H, [self._cells(i) for i in self._shown], "discipline_%s" % (self.month.currentData() or ""))
