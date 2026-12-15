# -*- coding: utf-8 -*-
"""100.35.0 — القائمة «الملكية» (التصاميم ١٣–١٧): لما تضغط على مجموعة بالشريط بتنزل لوحة كحلي زجاجية بإطار ذهبي:
تبويبات المجموعات جوّاها (Alt+1…)، بحث، بطاقة كبيرة حية للمجموعة، أيقونات لامعة ثلاثية الأبعاد لكل صفحة مع شرح
وأرقام حية، وعلى الجنب المفضلة وآخر نشاط وملاحظة بكرة، وأزرار سريعة تحت. بتنفتح بحركة ناعمة."""
import json
from datetime import date

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRectF, Qt, QTimer
from PySide6.QtGui import QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QRadialGradient
from PySide6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea,
                               QVBoxLayout, QWidget)

from ..i18n import T
from . import theme

GOLD, GOLD_L, NAVY = "#C99A2E", "#F3D98B", "#0B1430"
HERO_PREF = ("liveboard", "reports", "payroll", "devices", "users", "settings")


def _clear(lay):
    """يفضّي التخطيط ويخفي ويحذف عناصره فوراً (حتى ما تضل ظاهرة لحد ما ينحذفوا)."""
    while lay.count():
        it = lay.takeAt(0); w = it.widget()
        if w is not None:
            w.hide(); w.setParent(None); w.deleteLater()
        elif it.layout() is not None:
            _clear(it.layout())


def _font(px, bold=True):
    f = QFont(); f.setPixelSize(px); f.setBold(bold); return f


class Glossy(QWidget):
    """أيقونة لامعة: مربع متدرّج بلوني القسم + لمعة فوق + الرمز الأبيض (من theme.badge)."""
    def __init__(self, ic, c1, c2, size=52):
        super().__init__(); self.ic, self.c1, self.c2, self.s = ic, c1, c2, size; self.setFixedSize(size, size)
        self.pm = theme.badge(ic, c1, c2, size).pixmap(size, size)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); s = self.s; r = QRectF(1, 1, s - 2, s - 2)
        sh = QColor(self.c2); sh.setAlpha(90); p.setPen(Qt.NoPen); p.setBrush(sh); p.drawRoundedRect(r.adjusted(3, 6, -3, 2), s * .3, s * .3)
        p.drawPixmap(r.toRect(), self.pm)
        hl = QLinearGradient(r.topLeft(), QPointF(r.left(), r.center().y())); hl.setColorAt(0, QColor(255, 255, 255, 120)); hl.setColorAt(1, QColor(255, 255, 255, 0))
        path = QPainterPath(); path.addRoundedRect(r.adjusted(3, 3, -3, -s * .48), s * .26, s * .26); p.fillPath(path, hl)


class Tile(QPushButton):
    """بطاقة صفحة: أيقونة لامعة، الاسم، سطر شرح، وشارة (عدد أحمر أو «جديد» ذهبي)."""
    def __init__(self, key, title, sub, ic, c1, c2, badge=""):
        super().__init__(); self.key, self.title_ = key, title
        self.setCursor(Qt.PointingHandCursor); self.setMinimumHeight(118); self.setObjectName("rtile"); self.setToolTip(sub)
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 10); v.setSpacing(4)
        top = QHBoxLayout(); g = Glossy(ic, c1, c2, 48); g.setAttribute(Qt.WA_TransparentForMouseEvents); top.addWidget(g); top.addStretch()
        self.badge = QLabel(badge, self); self.badge.setAttribute(Qt.WA_TransparentForMouseEvents)
        self._badge_style(badge); top.addWidget(self.badge, 0, Qt.AlignTop); v.addLayout(top); self.badge.setVisible(bool(badge))
        t = QLabel(title); t.setStyleSheet("color:#F8FAFC;font-size:15px;font-weight:900;background:transparent"); t.setAttribute(Qt.WA_TransparentForMouseEvents)
        s = QLabel(sub); s.setStyleSheet("color:#94A3B8;font-size:11.5px;font-weight:700;background:transparent"); s.setAttribute(Qt.WA_TransparentForMouseEvents)
        s.setWordWrap(False); fm = s.fontMetrics(); s.setText(fm.elidedText(sub, Qt.ElideRight, 200))
        v.addWidget(t); v.addWidget(s)
        self.setStyleSheet("QPushButton#rtile{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(255,255,255,20),stop:1 rgba(255,255,255,6));"
                           "border:1px solid rgba(255,255,255,24);border-radius:20px;text-align:right}"
                           "QPushButton#rtile:hover,QPushButton#rtile:focus{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(243,217,139,55),stop:1 rgba(243,217,139,10));"
                           "border:1.5px solid rgba(243,217,139,190)}")

    def _badge_style(self, b):
        new = b in (T("جديد"), "جديد")
        self.badge.setStyleSheet("border-radius:10px;padding:1px 8px;font-weight:900;font-size:11px;%s" %
                                 ("background:#F3D98B;color:#0B1430" if new else "background:#EF4444;color:#FFFFFF"))

    def set_badge(self, b):
        self.badge.setText(str(b or "")); self.badge.setVisible(bool(b)); self._badge_style(str(b or ""))


class Ring(QWidget):
    """دائرة الحاضرين: [(قيمة، لون)] من أصل total، والرقم بالنص."""
    def __init__(self):
        super().__init__(); self.parts, self.total, self.big, self.small = [], 1, "—", ""; self.setFixedSize(150, 150)

    def set(self, parts, total, big, small):
        self.parts, self.total, self.big, self.small = parts, max(1, total), big, small; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(10, 10, 130, 130)
        p.setPen(QPen(QColor(255, 255, 255, 22), 14)); p.drawArc(r, 0, 360 * 16)
        start = 90 * 16
        for v, col in self.parts:
            span = -int(360 * 16 * min(1.0, v / self.total))
            p.setPen(QPen(QColor(col), 14, Qt.SolidLine, Qt.FlatCap)); p.drawArc(r, start, span); start += span
        p.setPen(QColor("#FFFFFF")); p.setFont(_font(34)); p.drawText(QRectF(0, 38, 150, 46), Qt.AlignCenter, self.big)
        p.setPen(QColor("#94A3B8")); p.setFont(_font(12, False)); p.drawText(QRectF(0, 84, 150, 22), Qt.AlignCenter, self.small)


class RoyalNav(QFrame):
    """اللوحة نفسها (نافذة منبثقة). win = MainWindow."""
    def __init__(self, win, gi):
        super().__init__(win, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.win, self.gi = win, gi
        self.setAttribute(Qt.WA_TranslucentBackground, True); self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setProperty("royal_fixed", True)                 # مصمّمة للوضعين: الوضع الليلي ما يحوّل ألوانها
        self.setLayoutDirection(QApplication.instance().layoutDirection())
        outer = QHBoxLayout(self); outer.setContentsMargins(18, 22, 18, 18); outer.setSpacing(18)
        # ---- العمود الجانبي
        self.side = QVBoxLayout(); self.side.setSpacing(12)
        sw = QWidget(); sw.setLayout(self.side); sw.setFixedWidth(300); sw.setStyleSheet("background:transparent")
        # ---- الوسط
        mid = QVBoxLayout(); mid.setSpacing(14)
        tabs = QHBoxLayout(); tabs.setSpacing(6); self.tabs = []
        for k, (name, items) in enumerate(win.nav_items):
            b = QPushButton(_plain(name)); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setToolTip("Alt+%d" % (k + 1))
            b.setStyleSheet("QPushButton{background:transparent;color:#94A3B8;border:none;border-radius:13px;padding:8px 14px;font-weight:800;font-size:14px}"
                            "QPushButton:hover{color:#E2E8F0}QPushButton:checked{background:rgba(243,217,139,30);color:#F3D98B;border:1.5px solid rgba(243,217,139,130)}")
            b.clicked.connect(lambda _=False, i=k: self.show_group(i)); tabs.addWidget(b); self.tabs.append(b)
        tabs.addStretch()
        self.q = QLineEdit(); self.q.setPlaceholderText("🔍  " + T("ابحث عن صفحة…")); self.q.setFixedWidth(300); self.q.setClearButtonEnabled(True)
        self.q.setStyleSheet("QLineEdit{background:rgba(255,255,255,14);border:1px solid rgba(255,255,255,30);border-radius:13px;padding:8px 12px;color:#F8FAFC;font-weight:700}"
                             "QLineEdit:focus{border-color:#C99A2E}")
        self.q.textChanged.connect(self._filter); self.q.returnPressed.connect(self._enter); tabs.addWidget(self.q)
        mid.addLayout(tabs)
        self.grid_host = QWidget(); self.grid_host.setStyleSheet("background:transparent"); self.grid = QGridLayout(self.grid_host)
        self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(12)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(self.grid_host); sc.setFrameShape(QFrame.NoFrame)
        sc.setStyleSheet("QScrollArea{background:transparent}QScrollArea>QWidget>QWidget{background:transparent}"); sc.setProperty("no_scrollfx", True)
        mid.addWidget(sc, 1)
        self.foot = QHBoxLayout(); self.foot.setSpacing(8); mid.addLayout(self.foot)
        mw = QWidget(); mw.setLayout(mid); mw.setStyleSheet("background:transparent")
        from PySide6.QtGui import QKeySequence, QShortcut
        for k in range(min(9, len(self.tabs))):              # Alt+رقم جوّا القائمة (حتى والمؤشر بالبحث)
            QShortcut(QKeySequence("Alt+%d" % (k + 1)), self, activated=lambda k=k: self.show_group(k))
        outer.addWidget(sw); outer.addWidget(mw, 1)
        self._arrow_x = None

    # ---------------------------------------------------------------- الرسم
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect()).adjusted(6, 12, -6, -6)
        sh = QColor(3, 6, 16, 120)
        for k in range(6):
            sh.setAlpha(40 - k * 6); p.setPen(Qt.NoPen); p.setBrush(sh); p.drawRoundedRect(r.adjusted(-k, -k + 4, k, k + 6), 30 + k, 30 + k)
        g = QConicalGradient(r.center(), 200)
        for pos, col in ((0, QColor(243, 217, 139, 240)), (.25, QColor(201, 154, 46, 40)), (.5, QColor(129, 140, 248, 90)), (.75, QColor(243, 217, 139, 40)), (1, QColor(243, 217, 139, 240))):
            g.setColorAt(pos, col)
        p.setBrush(g); p.drawRoundedRect(r, 30, 30)
        inner = r.adjusted(2, 2, -2, -2)
        bg = QRadialGradient(QPointF(inner.right() - inner.width() * .1, inner.top()), inner.width() * .9)
        bg.setColorAt(0, QColor("#24346F")); bg.setColorAt(.45, QColor("#0E1838")); bg.setColorAt(1, QColor("#070C20"))
        p.setBrush(bg); p.drawRoundedRect(inner, 28, 28)
        p.save(); clip = QPainterPath(); clip.addRoundedRect(inner, 28, 28); p.setClipPath(clip)
        for cx, cy, rad, col in ((inner.left() + inner.width() * .35, inner.top() - 60, 300, QColor(233, 196, 106, 55)),
                                 (inner.right() - inner.width() * .25, inner.bottom() + 80, 280, QColor(99, 102, 241, 45))):
            rg = QRadialGradient(QPointF(cx, cy), rad); rg.setColorAt(0, col); rg.setColorAt(1, QColor(0, 0, 0, 0)); p.setBrush(rg); p.drawEllipse(QPointF(cx, cy), rad, rad)
        p.restore()
        if self._arrow_x is not None:                         # السهم تحت زر المجموعة
            x = self._arrow_x; path = QPainterPath(QPointF(x - 11, r.top() + 1)); path.lineTo(x, r.top() - 11); path.lineTo(x + 11, r.top() + 1); path.closeSubpath()
            p.setBrush(QColor("#1D2A5C")); p.setPen(QPen(QColor(GOLD_L), 1.5)); p.drawPath(path)

    # ---------------------------------------------------------------- المحتوى
    def show_group(self, gi):
        self.gi = gi; self.hero, self.hero_key = None, None
        for k, b in enumerate(self.tabs):
            b.setChecked(k == gi)
        name, items = self.win.nav_items[gi]
        _clear(self.grid); self.tiles = []
        from .app import SECTIONS
        hero_key = next((k for k in HERO_PREF if any(k == x[0] for x in items)), None)
        cols = 5 if self.width() == 0 or self.width() > 1300 else 4
        r = c = 0
        if hero_key:
            self.hero, self.hero_key = self._hero(hero_key, items), hero_key
            self.hero.title_ = next(x[1] for x in items if x[0] == hero_key)
            self.grid.addWidget(self.hero, 0, 0, 3, 1); c = 1
        badges = self._badges()
        for key, title, ic, c1, c2 in items:
            if key == hero_key:
                continue
            sub = T(SECTIONS.get(key, ("", "", "", "", "", ""))[5]) if key in SECTIONS else ""
            t = Tile(key, title, sub, ic, c1, c2, badges.get(key, ""))
            t.clicked.connect(lambda _=False, k=key: self._open(k)); self.tiles.append(t)
            self.grid.addWidget(t, r, c)
            c += 1
            if c >= cols:
                r, c = r + 1, (1 if hero_key and r + 1 < 3 else 0)
        for k in range(cols):
            self.grid.setColumnStretch(k, 1)
        self._side(items)
        self._footer(gi, items)
        self.q.clear()

    def _hero(self, key, items):
        from PySide6.QtWidgets import QSizePolicy
        w = QPushButton(); w.setObjectName("rhero"); w.setCursor(Qt.PointingHandCursor); w.setMinimumWidth(300); w.setMinimumHeight(3 * 118 + 24)
        w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        w.setStyleSheet("QPushButton#rhero{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(16,185,129,48),stop:.55 rgba(243,217,139,24),stop:1 rgba(255,255,255,5));"
                        "border:1px solid rgba(110,231,183,90);border-radius:24px}QPushButton#rhero:hover{border-color:rgba(243,217,139,200)}")
        w.clicked.connect(lambda: self._open(key))
        v = QVBoxLayout(w); v.setContentsMargins(18, 16, 18, 16)
        it = next(x for x in items if x[0] == key)
        top = QHBoxLayout(); g = Glossy(it[2], it[3], it[4], 56); g.setAttribute(Qt.WA_TransparentForMouseEvents); top.addWidget(g); top.addStretch()
        live = QLabel("● " + (T("الشهر الحالي") if key == "payroll" else T("مباشر الآن"))); live.setStyleSheet("color:#6EE7B7;background:rgba(16,185,129,40);border-radius:10px;padding:3px 10px;font-weight:800")
        live.setAttribute(Qt.WA_TransparentForMouseEvents); top.addWidget(live, 0, Qt.AlignTop); v.addLayout(top)
        mid = QHBoxLayout(); self.ring = Ring(); self.ring.setAttribute(Qt.WA_TransparentForMouseEvents); mid.addWidget(self.ring)
        self.legend = QLabel(); self.legend.setStyleSheet("color:#CBD5E1;font-weight:800;font-size:13px;background:transparent"); self.legend.setAttribute(Qt.WA_TransparentForMouseEvents)
        mid.addWidget(self.legend, 1); v.addLayout(mid)
        t = QLabel(it[1]); t.setStyleSheet("color:#FFFFFF;font-size:19px;font-weight:900;background:transparent"); t.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hero_sub = QLabel(""); self.hero_sub.setStyleSheet("color:#94A3B8;font-size:12px;font-weight:700;background:transparent"); self.hero_sub.setAttribute(Qt.WA_TransparentForMouseEvents)
        v.addStretch(); v.addWidget(t); v.addWidget(self.hero_sub)
        QTimer.singleShot(0, self.ring, lambda: self._fill_hero(key))      # لو انحذفت البطاقة قبلها ما بينادى
        return w

    def _fill_hero(self, key):
        try:
            data = _cached(self.win, "hero_" + key, lambda: self._hero_data(key))
        except Exception:
            import logging
            logging.getLogger(__name__).exception("royal nav hero"); data = None
        if not data:
            self.ring.set([], 1, "—", ""); self.legend.setText(""); return
        self.ring.set(*data["ring"]); self.legend.setText(data["legend"]); self.hero_sub.setText(data["sub"])

    def _hero_data(self, key):
        repo = self.win.repo
        if key == "payroll":
            m = date.today().strftime("%Y-%m"); st = repo.payroll_state(m)["status"] if hasattr(repo, "payroll_state") else "open"
            lab = {"open": "مفتوح", "reviewed": "مراجعة", "approved": "معتمد", "paid": "مدفوع", "closed": "مقفل"}.get(st, st)
            n = int(repo.db.q("SELECT COUNT(*) AS n FROM employees WHERE active=1")[0]["n"] or 0)
            return {"ring": ([(1, GOLD_L)], 1, m[5:], m[:4]), "legend": "%s\n%s: %s\n%s: %d" % (T("كشف الشهر"), T("الحالة"), T(lab), T("موظفين"), n),
                    "sub": T("اضغط لفتح كشف الرواتب")}
        emps = [e for e in repo.employees() if e.get("active", 1)]
        today = date.today().isoformat()
        codes = {x["code"] for x in repo.db.q("SELECT DISTINCT code FROM punches WHERE ts>=?", (today + " 00:00:00",))}
        present = sum(1 for e in emps if e["code"] in codes)
        off = 0
        try:
            from .. import attendance as A
            off = sum(1 for e, _k, _d in A.who_off(repo, date.today()) if e.get("code") not in codes)   # اللي بصم ما بينحسب مرتين
        except Exception:
            pass
        absent = max(0, len(emps) - present - off)
        return {"ring": ([(present, "#6EE7B7"), (off, "#475569"), (absent, "#FCA5A5")], max(1, len(emps)), str(present), T("من %d") % len(emps)),
                "legend": "● %s %d\n● %s %d\n● %s %d" % (T("حاضر"), present, T("إجازة / راحة"), off, T("ما بصم"), absent),
                "sub": T("عدّاد حي · بيتحدّث كل دقيقة")}

    def _badges(self):
        return _cached(self.win, "badges", self._badges_now)

    def _badges_now(self):
        repo, out = self.win.repo, {}
        for key, sql in (("leaves", "SELECT COUNT(*) AS n FROM leaves WHERE status='pending'"),
                         ("loans", "SELECT COUNT(*) AS n FROM hr_loan_requests WHERE status='pending'"),
                         ("overtime", "SELECT COUNT(*) AS n FROM ot_requests WHERE status='pending'")):
            try:
                n = int(repo.db.q(sql)[0]["n"] or 0)
                if n:
                    out[key] = str(n)
            except Exception:
                pass
        for k in NEW_KEYS:
            if not repo.setting(_seen_key(self.win, k), ""):
                out.setdefault(k, T("جديد"))
        return out

    def _side(self, items):
        _clear(self.side)
        box = lambda: (lambda f: (f.setStyleSheet("QFrame{background:rgba(255,255,255,12);border:1px solid rgba(255,255,255,22);border-radius:20px}"
                                                  "QLabel{background:transparent;border:none}"), f)[1])(QFrame())
        fav = box(); fv = QVBoxLayout(fav); fv.setContentsMargins(14, 12, 14, 12)
        h = QLabel("⭐  " + T("المفضلة")); h.setStyleSheet("color:#F3D98B;font-weight:900;font-size:14px"); fv.addWidget(h)
        row = QHBoxLayout(); row.setSpacing(6)
        allitems = {x[0]: x for _, its in self.win.nav_items for x in its}
        for key in favorites(self.win, items):
            x = allitems.get(key)
            if not x:
                continue
            b = QPushButton(); b.setCursor(Qt.PointingHandCursor); b.setToolTip(x[1]); b.setFixedHeight(84)
            b.setStyleSheet("QPushButton{background:transparent;border:none;border-radius:14px}QPushButton:hover{background:rgba(255,255,255,16)}")
            bl = QVBoxLayout(b); bl.setContentsMargins(2, 4, 2, 2); bl.setSpacing(4); g = Glossy(x[2], x[3], x[4], 44); g.setAttribute(Qt.WA_TransparentForMouseEvents)
            bl.addWidget(g, 0, Qt.AlignHCenter); lb = QLabel(x[1]); lb.setAlignment(Qt.AlignCenter); lb.setAttribute(Qt.WA_TransparentForMouseEvents)
            lb.setStyleSheet("color:#CBD5E1;font-size:11px;font-weight:800"); lb.setText(lb.fontMetrics().elidedText(x[1], Qt.ElideRight, 64)); bl.addWidget(lb)
            b.clicked.connect(lambda _=False, k=key: self._open(k)); row.addWidget(b)
        fv.addLayout(row); self.side.addWidget(fav)
        act = box(); av = QVBoxLayout(act); av.setContentsMargins(14, 12, 14, 12); av.setSpacing(6)
        h2 = QLabel("🕘  " + T("آخر نشاط")); h2.setStyleSheet("color:#F3D98B;font-weight:900;font-size:14px"); av.addWidget(h2)
        try:                                             # 100.35.3: آخر نشاط (سجل التدقيق) بس لمين عنده صلاحيته
            rows = self.win.repo.audit_page(0, 5) if self.win.can_sec("audit") else []
        except Exception:
            rows = []
        for a in rows:
            lb = QLabel("<b style='color:#F1F5F9'>%s</b><br><span style='color:#94A3B8;font-size:11px'>%s · %s</span>" % (
                _esc(_short(a.get("what", ""), 46)), _esc(a.get("usr", "")), _esc(str(a.get("ts", ""))[5:16])))
            lb.setWordWrap(True); lb.setStyleSheet("font-size:12.5px;padding:4px 0;border-top:1px solid rgba(255,255,255,14)"); av.addWidget(lb)
        if not rows:
            e = QLabel(T("ما في نشاط بعد")); e.setStyleSheet("color:#94A3B8"); av.addWidget(e)
        av.addStretch(); self.side.addWidget(act, 1)
        note = box(); note.setStyleSheet("QFrame{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(243,217,139,45),stop:1 rgba(243,217,139,12));"
                                         "border:1px solid rgba(243,217,139,100);border-radius:20px}QLabel{background:transparent;border:none}")
        nv = QVBoxLayout(note); nv.setContentsMargins(14, 12, 14, 12)
        t1 = QLabel("🌙  " + T("بكرة")); t1.setStyleSheet("color:#F3D98B;font-weight:900;font-size:14px"); nv.addWidget(t1)
        self.note_lbl = QLabel("…"); self.note_lbl.setWordWrap(True); self.note_lbl.setStyleSheet("color:#E2E8F0;font-weight:800;font-size:12.5px"); nv.addWidget(self.note_lbl)
        self.side.addWidget(note)
        QTimer.singleShot(0, self.note_lbl, self._fill_note)

    def _fill_note(self):
        try:
            from .notify import tomorrow_rows, KIND_LABEL
            day, rows = _cached(self.win, "tomorrow", lambda: tomorrow_rows(self.win.repo))
            cnt = {}
            for r in rows:
                cnt[r["kind"]] = cnt.get(r["kind"], 0) + 1
            txt = "، ".join("%d %s" % (n, T(KIND_LABEL[k][1])) for k, n in cnt.items() if k in KIND_LABEL)
            self.note_lbl.setText((T("%d موظفين ما عندهم دوام") % len(rows) + (" · " + txt if txt else "")) if rows else T("الكل عنده دوام بكرة"))
        except Exception:
            self.note_lbl.setText("—")

    def _footer(self, gi, items):
        _clear(self.foot)
        keys = [x[0] for x in items]
        acts = []
        if "employees" in keys:
            acts += [("➕  " + T("إضافة موظف"), lambda: self._run("employees", "on_add")), ("📥  " + T("استيراد من Excel"), lambda: self._run("employees", "on_import_xlsx"))]
        if "reports" in keys or "leaves" in keys:
            acts += [("📋  " + T("حضور اليوم"), lambda: self._open("liveboard" if self.win.can_sec("liveboard") else "reports")),
                     ("🌙  " + T("مين إجازة بكرة؟"), lambda: (self.close(), self.win.notify.open_panel() if hasattr(self.win, "notify") else None))]
        if "payroll" in keys:
            acts += [("🔒  " + T("إقفال رواتب الشهر"), lambda: self._open("payclose")), ("📒  " + T("كشف حساب الموظفين"), lambda: self._open("ledger"))]
        acts.append(("🔍  " + T("بحث سريع"), lambda: (self.close(), self.win._open_search())))
        for k, (txt, fn) in enumerate(acts[:4]):
            b = QPushButton(txt); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(44); b.clicked.connect(fn); b.setObjectName("rqa%d" % k)
            b.setStyleSheet(("QPushButton#rqa0{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none;border-radius:14px;padding:0 18px;font-weight:900}"
                             "QPushButton#rqa0:hover{background:#F3D98B;color:#0B1430}"
                             if k == 0 else "QPushButton#rqa%d{background:rgba(255,255,255,14);color:#E2E8F0;border:1px solid rgba(255,255,255,30);border-radius:14px;padding:0 16px;font-weight:800}"
                             "QPushButton#rqa%d:hover{border-color:#C99A2E;color:#FFFFFF}" % (k, k)))
            self.foot.addWidget(b)
        self.foot.addStretch()
        hint = QLabel("Esc " + T("للإغلاق") + " · Alt+1…%d " % len(self.tabs) + T("للمجموعات") + " · Enter " + T("للفتح"))
        hint.setStyleSheet("color:#64748B;font-weight:800;font-size:12px;background:transparent"); self.foot.addWidget(hint)

    # ---------------------------------------------------------------- تفاعل
    def _filter(self, text):
        q = (text or "").strip().casefold()
        for t in self.tiles + ([self.hero] if self.hero is not None else []):
            key = t.key if t is not self.hero else self.hero_key
            t.setVisible(not q or q in t.title_.casefold() or q in key)

    def _enter(self):
        if self.hero is not None and not self.hero.isHidden() and (self.q.text().strip() or not self.tiles):
            return self._open(self.hero_key)
        vis = [t for t in self.tiles if not t.isHidden()]
        if vis:
            self._open(vis[0].key)

    def _open(self, key):
        self.close()
        if key in NEW_KEYS and _can(self.win, key):
            try:
                self.win.repo.set_setting(_seen_key(self.win, key), "1"); _CACHE.pop((id(self.win), "badges"), None)
            except Exception:
                pass
        self.win.open(key)

    def _run(self, key, meth):
        self._open(key)
        try:
            pg = self.win.page(key)
        except Exception:
            pg = None
        fn = getattr(pg, meth, None)
        act = "delete" if meth.startswith("on_del") else "add" if meth.startswith(("on_add", "on_import")) else None
        if fn and act and hasattr(pg, "need_act") and not pg.need_act(act):
            return                                       # 100.35.3: الاختصار ما بيتخطّى منع العملية بالقسم
        if fn:
            QTimer.singleShot(50, fn)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            return self.close()
        if e.modifiers() & Qt.AltModifier and Qt.Key_1 <= e.key() <= Qt.Key_9:
            k = e.key() - Qt.Key_1
            if k < len(self.tabs):
                return self.show_group(k)
        super().keyPressEvent(e)

    def show_under(self, anchor, bar):
        """تحت شريط المجموعات، بالنص، وعرضها حسب الشاشة؛ بحركة نزول ناعمة."""
        scr = (anchor.screen() or QApplication.primaryScreen()).availableGeometry()
        w = min(1560, scr.width() - 40); self.setFixedWidth(w)
        self.show_group(self.gi); self.adjustSize()
        gp = bar.mapToGlobal(QPoint(0, bar.height())); cx = bar.mapToGlobal(QPoint(bar.width() // 2, 0)).x()
        room = scr.bottom() - (gp.y() + 2) - 10
        h = min(self.sizeHint().height(), room); self.resize(w, max(min(560, room), h))
        x = max(scr.left() + 20, min(cx - w // 2, scr.right() - w - 20)); y = gp.y() + 2
        ax = anchor.mapToGlobal(QPoint(anchor.width() // 2, 0)).x() - x; self._arrow_x = max(60, min(w - 60, ax))
        self.setWindowOpacity(0.0); self.move(x, y - 14); self.show(); self.raise_(); self.activateWindow(); self.q.setFocus()
        a1 = QPropertyAnimation(self, b"windowOpacity", self); a1.setDuration(220); a1.setStartValue(0.0); a1.setEndValue(1.0); a1.setEasingCurve(QEasingCurve.OutCubic)
        a2 = QPropertyAnimation(self, b"pos", self); a2.setDuration(260); a2.setStartValue(QPoint(x, y - 14)); a2.setEndValue(QPoint(x, y)); a2.setEasingCurve(QEasingCurve.OutCubic)
        a1.start(); a2.start(); self._anims = (a1, a2)


NEW_KEYS = ("ledger", "raises", "payclose", "paycost", "overtime", "discipline")
_CACHE = {}
TTL = 60.0


def _cached(win, name, fn):
    """نتائج القاعدة (البطاقة الحية، الشارات، ملاحظة بكرة) بتنحفظ دقيقة لكل نافذة — فتح القائمة ما بيستنى القاعدة كل مرة."""
    import time
    k = (id(win), name); hit = _CACHE.get(k)
    if hit and time.time() - hit[0] < TTL:
        return hit[1]
    val = fn(); _CACHE[k] = (time.time(), val)
    return val


def _can(win, key):
    try:
        return bool(win.can_sec(key))
    except Exception:
        return True


def _user(win):
    try:
        return str((win.user or {}).get("username", "")).lower()
    except AttributeError:
        return ""


def _seen_key(win, key):
    return "seen_%s_%s" % (key, _user(win))


def _use(win):
    try:
        use = json.loads(win.repo.setting("nav_use_" + _user(win), "") or "{}")
    except (ValueError, TypeError, AttributeError):
        use = {}
    if not isinstance(use, dict):
        return {}
    pend = getattr(win, "_nav_use_pending", None) or {}
    out = {}
    for k, v in list(use.items()) + list(pend.items()):
        try:
            out[str(k)] = out.get(str(k), 0) + int(v or 0)
        except (TypeError, ValueError):
            pass
    return out


def favorites(win, items):
    """أكثر 4 صفحات بتفتحها (من عدّاد الاستعمال)، وإلا أول 4 بالمجموعة."""
    use = _use(win)
    ok = {x[0] for _, its in win.nav_items for x in its}
    top = [k for k, _ in sorted(use.items(), key=lambda kv: -int(kv[1] or 0)) if k in ok][:4]
    for x in items:
        if len(top) >= 4:
            break
        if x[0] not in top:
            top.append(x[0])
    return top


def count_use(win, key):
    """بنعدّ بالذاكرة ومنكتب للقاعدة مرة كل نص دقيقة (مش مع كل فتح صفحة)."""
    pend = getattr(win, "_nav_use_pending", None)
    if pend is None:
        pend = win._nav_use_pending = {}
    pend[key] = pend.get(key, 0) + 1
    if not getattr(win, "_nav_use_timer", False):
        win._nav_use_timer = True
        QTimer.singleShot(30000, lambda: flush_use(win))


def flush_use(win):
    try:
        win._nav_use_timer = False
        if not getattr(win, "_nav_use_pending", None):
            return
        use = _use(win); win._nav_use_pending = {}
        if len(use) > 80:
            use = dict(sorted(use.items(), key=lambda kv: -kv[1])[:60])
        win.repo.set_setting("nav_use_" + _user(win), json.dumps(use))
    except (RuntimeError, AttributeError):
        pass
    except Exception:
        import logging
        logging.getLogger(__name__).exception("nav usage flush failed")


def _plain(s):
    import re
    return re.sub(r"^[^\w]+\s*", "", str(s or ""), flags=re.UNICODE).strip() or str(s or "")


def _short(s, n):
    s = str(s or "")
    return s if len(s) <= n else s[:n - 1] + "…"


def _esc(s):
    import html
    return html.escape(str(s or ""))

