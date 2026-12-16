# -*- coding: utf-8 -*-
"""100.39.0 — القائمة المنسدلة «شكل 2» (المعتمد): لما تضغط على مجموعة بالشريط بتنزل لوحة بيضاء واضحة (كحلية بالوضع الليلي،
بلا أي تأثير زجاجي): اسم المجموعة وبحث فوق، وصفحات المجموعة مقسومة لأقسام بعناوين ذهبية، كل صفحة أيقونة ملوّنة كبيرة
تحتها اسمها وسطر شرح، والرقم الأحمر على الأيقونة = شي بيستناك. تحت: أزرار سريعة خاصة بالمجموعة.
Alt+1… للتبديل بين المجموعات، Enter للفتح، Esc للإغلاق. بتنفتح بحركة ناعمة قصيرة."""
import json

from PySide6.QtCore import QEasingCurve, QPoint, QPointF, QPropertyAnimation, QRect, QRectF, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QFont, QFontMetrics, QPainter, QPainterPath, QPen
from PySide6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QPushButton, QScrollArea, QVBoxLayout, QWidget

from ..i18n import T
from . import theme

GOLD, GOLD_L, NAVY = "#C99A2E", "#F3D98B", "#0E1838"
# تقسيم صفحات كل مجموعة: (العنوان، مفاتيح الصفحات). صفحة غير مذكورة تنضاف لآخر قسم بمجموعتها تلقائياً.
CATS = (("الأساسي", ("liveboard", "employees", "departments", "files")),
        ("المستندات والعقود", ("esign", "letters", "contracts")),
        ("الانضباط والتقييم", ("warnings", "custody", "reviews")),
        ("الذكاء والتوقع", ("ask", "predict", "roster")),
        ("الورديات والإجازات", ("shifts", "schedule", "leaves")),
        ("الحضور والتقارير", ("reports", "attsearch", "followup", "charts")),
        ("الرقابة والاعتماد", ("overtime", "discipline", "tamper")),
        ("الرواتب الشهرية", ("payroll", "payclose", "paycost")),
        ("الحسابات والسلف", ("ledger", "loans", "adjust")),
        ("التغييرات والقواعد", ("raises", "rules", "eos")),
        ("ربط الجوالات", ("emplink", "mgrlink", "appctl")),
        ("الأجهزة والشبكة", ("devices", "doors", "network", "netdiag", "secsrv", "ports")),
        ("الحماية والمتابعة", ("shield", "status", "bcast", "auto")),
        ("المستخدمون والفروع", ("users", "units", "audit", "changes")),
        ("البيانات والترخيص", ("backup", "dbsettings", "license")),
        ("المساعدة والتحديث", ("update", "guide", "help", "support")),
        ("الإعدادات", ("settings", "appearance", "company", "reportdesign")),
        ("النظام والدعم", ("health", "sqlserver", "contactus")))
_CAT_OF = {k: n for n, ks in CATS for k in ks}
TILE_W, TILE_H, ICON = 118, 158, 72
TILE_H_MAX = 236                     # 100.39.1: البلاطة بتطول على قد نصّها (لحد هالحد) بدل ما ينقصّ الشرح
_FL = int(Qt.AlignHCenter | Qt.AlignTop | Qt.TextWordWrap)


def _clear(lay):
    """يفضّي التخطيط ويخفي ويحذف عناصره فوراً (حتى ما تضل ظاهرة لحد ما ينحذفوا)."""
    while lay.count():
        it = lay.takeAt(0); w = it.widget()
        if w is not None:
            w.hide(); w.setParent(None); w.deleteLater()
        elif it.layout() is not None:
            _clear(it.layout())


def _dark():
    return bool(getattr(theme, "DARK", False))


def sections(items):
    """[(عنوان القسم، [عناصر])] بترتيب CATS؛ ما لا قسم له يلحق آخر قسم."""
    out, idx = [], {}
    for it in items:
        name = _CAT_OF.get(it[0])
        if name is None:
            name = out[-1][0] if out else "أخرى"
        if name not in idx:
            idx[name] = len(out); out.append((name, []))
        out[idx[name]][1].append(it)
    order = {n: i for i, (n, _k) in enumerate(CATS)}
    out.sort(key=lambda x: order.get(x[0], 999))
    return out


class _BadgeText:
    """واجهة صغيرة للشارة (text) — tile.badge.text()."""
    def __init__(self, tile):
        self._t = tile

    def text(self):
        return self._t._badge


class _FitScroll(QScrollArea):
    """منطقة تمرير شفافة بتاخد طول محتواها (فالقائمة بتضل على قد أيقوناتها)، وبتتمرّر بس لما الشاشة ما بتساع."""
    def __init__(self):
        super().__init__(); self.setWidgetResizable(True); self.setFrameShape(QFrame.NoFrame)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.setStyleSheet("QScrollArea{background:transparent;border:none}")
        self.viewport().setAutoFillBackground(False); self.setProperty("no_scrollfx", True)   # بلا علامة «في المزيد تحت» فوق الأيقونات (المسطرة ظاهرة)

    def sizeHint(self):
        w = self.widget()
        if w is None:
            return super().sizeHint()
        s = w.sizeHint(); sb = self.verticalScrollBar().sizeHint().width()
        return QSize(s.width() + sb, s.height())

    def minimumSizeHint(self):
        w = self.widget()
        return QSize(w.minimumSizeHint().width() if w is not None else 0, 60)


class Tile(QPushButton):
    """صفحة بالقائمة (مرسومة، مقاس ثابت): أيقونة ملوّنة كبيرة بظل ناعم بلونها — بلا لمعة زجاجية — تحتها الاسم وسطر شرح،
    وشارة حمراء (عدد ينتظرك) أو ذهبية («جديد») على زاوية الأيقونة."""
    def __init__(self, key, title, sub, ic, c1, c2, badge="", ar=""):
        super().__init__(); self.key, self.title_, self.sub, self._badge = key, title, sub, str(badge or ""); self.ar_title = ar or title
        self.setCursor(Qt.PointingHandCursor); self.setToolTip(sub); self.setFixedSize(TILE_W, TILE_H); self.badge = _BadgeText(self)
        self.pm = theme.lux(ic, ICON).pixmap(ICON, ICON); self.c2 = QColor(theme.ICON_COLORS.get(ic, theme.BLUE)[1])

    def set_badge(self, b):
        self._badge = str(b or ""); self.update()

    def _fonts(self):
        f = QFont(self.font()); f.setPixelSize(14); f.setBold(True)
        f2 = QFont(f); f2.setPixelSize(10); f2.setBold(False)
        return f, f2

    def text_h(self):
        """100.39.1: ارتفاع الاسم والشرح ملفوفين على عرض البلاطة — كان الاسم محصور بـ 40px والشرح ينقصّ من تحت
        (مثلاً «التحليلات التنبؤية» و«الانضباط الشهري» سطر الشرح الثالث ما كان يبيّن، وبالإنجليزي لحد سطرين)."""
        f, f2 = self._fonts(); w = TILE_W - 6
        th = QFontMetrics(f).boundingRect(QRect(0, 0, w, 10000), _FL, self.title_).height()
        sh = QFontMetrics(f2).boundingRect(QRect(0, 0, w, 10000), _FL, self.sub).height() if self.sub else 0
        return th, sh

    def need_h(self):
        th, sh = self.text_h()
        return 10 + ICON + 8 + th + 2 + sh + 6

    def enterEvent(self, e):
        self.update(); super().enterEvent(e)

    def leaveEvent(self, e):
        self.update(); super().leaveEvent(e)

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform); d = _dark()
        r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        if self.underMouse() or self.hasFocus():
            path = QPainterPath(); path.addRoundedRect(r, 18, 18); p.fillPath(path, QColor("#1E2A52" if d else "#F6EFDC"))
            p.setPen(QPen(QColor("#C99A2E" if d else "#E9D7A8"), 1.5)); p.drawPath(path)
        x = (self.width() - ICON) / 2; y = 10; sh = QColor(self.c2); p.setPen(Qt.NoPen)
        for k, a in ((7, 22), (4, 38)):
            sh.setAlpha(a); p.setBrush(sh); p.drawRoundedRect(QRectF(x + 5, y + k + 1, ICON - 10, ICON - 6), 20, 20)
        p.drawPixmap(int(x), y, self.pm)
        if self._badge:
            f = QFont(self.font()); f.setPixelSize(11); f.setBold(True); p.setFont(f)
            w = max(21, p.fontMetrics().horizontalAdvance(self._badge) + 12); br = QRectF(x - 7, y - 6, w, 20)
            new = self._badge in (T("جديد"), "جديد")
            p.setPen(QPen(QColor("#111A36" if d else "#FFFFFF"), 2)); p.setBrush(QColor(GOLD_L if new else "#DC2626")); p.drawRoundedRect(br, 10, 10)
            p.setPen(QColor(NAVY if new else "#FFFFFF")); p.drawText(br, Qt.AlignCenter, self._badge)
        f, f2 = self._fonts(); th, _sh = self.text_h()
        p.setFont(f); p.setPen(QColor("#F1F5F9" if d else "#141B3A"))
        tr = QRectF(3, y + ICON + 8, self.width() - 6, th + 1); p.drawText(tr, _FL, self.title_)
        p.setFont(f2); p.setPen(QColor("#A3B1C9" if d else "#5F6479"))   # 100.39.1: الشرح تحت الأيقونة أوضح (كان 3.2:1)
        sr = QRectF(3, tr.top() + th + 2, self.width() - 6, max(0.0, self.height() - (tr.top() + th + 2) - 3))
        p.setClipRect(sr); p.drawText(sr, _FL, self.sub); p.end()


class RoyalNav(QFrame):
    """اللوحة نفسها (نافذة منبثقة). win = MainWindow."""
    def __init__(self, win, gi):
        super().__init__(win, Qt.Popup | Qt.FramelessWindowHint | Qt.NoDropShadowWindowHint)
        self.win, self.gi = win, gi; self.tiles = []
        self.setAttribute(Qt.WA_TranslucentBackground, True); self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setProperty("royal_fixed", True)                 # ألوانها محسوبة هنا للوضعين: الوضع الليلي ما يحوّلها مرة ثانية
        self.setLayoutDirection(QApplication.instance().layoutDirection())
        d = _dark(); ink = "#F1F5F9" if d else NAVY
        v = QVBoxLayout(self); v.setContentsMargins(34, 34, 34, 28); v.setSpacing(8)
        top = QHBoxLayout(); top.setSpacing(12)
        self.gicon = QLabel(); self.gicon.setFixedSize(44, 44); self.gicon.setAlignment(Qt.AlignCenter)
        self.gicon.setStyleSheet("background:%s;border-radius:14px" % ("#1D2D6B" if d else NAVY))
        self.gtitle = QLabel(""); self.gtitle.setStyleSheet("color:%s;font-size:24px;font-weight:900;background:transparent" % ink)
        top.addWidget(self.gicon); top.addWidget(self.gtitle); top.addStretch()
        self.q = QLineEdit(); self.q.setPlaceholderText("🔍  " + T("ابحث عن صفحة…")); self.q.setFixedWidth(320); self.q.setClearButtonEnabled(True)
        self.q.setStyleSheet("QLineEdit{background:%s;border:1.5px solid %s;border-radius:14px;padding:9px 14px;color:%s;font-weight:700}"
                             "QLineEdit:focus{border-color:#C99A2E}" % (("#0B1430", "#33447F", "#F8FAFC") if d else ("#FFFFFF", "#E9E3D3", NAVY)))
        self.q.textChanged.connect(self._filter); self.q.returnPressed.connect(self._enter); top.addWidget(self.q)
        v.addLayout(top)
        # تبويبات المجموعات (مخفية): تبقى لاختصار Alt+رقم ولمعرفة المجموعة المفتوحة
        self.tabs = []
        for k, (_name, _items) in enumerate(win.nav_items):
            b = QPushButton(self); b.setCheckable(True); b.hide(); self.tabs.append(b)
        # 100.39.1: الأيقونات جوّا منطقة تمرير: على شاشة 768 القائمة الطويلة كانت تنقصّ من تحت (وتختفي الأزرار والشرح)
        inner = QWidget(); inner.setStyleSheet("background:transparent"); self.body = QVBoxLayout(inner); self.body.setContentsMargins(0, 0, 0, 0); self.body.setSpacing(2)
        self.scroll = _FitScroll(); self.scroll.setWidget(inner); v.addWidget(self.scroll, 1)
        line = QFrame(); line.setFixedHeight(1); line.setStyleSheet("background:%s" % ("#2A3A7A" if d else "#EFE8D6")); v.addWidget(line)
        self.foot = QHBoxLayout(); self.foot.setSpacing(10); self.foot.setContentsMargins(0, 8, 0, 0); v.addLayout(self.foot)
        from PySide6.QtGui import QKeySequence, QShortcut
        for k in range(min(9, len(self.tabs))):              # Alt+رقم جوّا القائمة (حتى والمؤشر بالبحث)
            QShortcut(QKeySequence("Alt+%d" % (k + 1)), self, activated=lambda k=k: self.show_group(k))
        self._arrow_x = None; self._maxw = 1720

    # ---------------------------------------------------------------- الرسم
    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); d = _dark()
        r = QRectF(self.rect()).adjusted(14, 16, -14, -14)
        sh = QColor(10, 16, 40)
        for k in range(7):
            sh.setAlpha(26 - k * 3); p.setPen(Qt.NoPen); p.setBrush(sh); p.drawRoundedRect(r.adjusted(-k * 1.6, -k + 4, k * 1.6, k * 1.6 + 6), 30 + k, 30 + k)
        path = QPainterPath(); path.addRoundedRect(r, 28, 28)
        bg, bd = (QColor("#111A36"), QColor("#C99A2E")) if d else (QColor("#FFFFFF"), QColor("#EAD9A9"))
        if self._arrow_x is not None:                         # السهم تحت زر المجموعة
            x = self._arrow_x; a = QPainterPath(QPointF(x - 12, r.top() + 1)); a.lineTo(x, r.top() - 11); a.lineTo(x + 12, r.top() + 1); a.closeSubpath(); path = path.united(a)
        p.fillPath(path, bg); p.setPen(QPen(bd, 1.5)); p.setBrush(Qt.NoBrush); p.drawPath(path); p.end()

    # ---------------------------------------------------------------- المحتوى
    def show_group(self, gi):
        self.gi = gi
        for k, b in enumerate(self.tabs):
            b.setChecked(k == gi)
        name, items = self.win.nav_items[gi]
        from .app import NAV_ICONS, SECTIONS
        from . import design2
        d = _dark()
        try:
            self.gicon.setPixmap(design2.nav_icon(NAV_ICONS[gi] if gi < len(NAV_ICONS) else "settings").pixmap(26, 26))
        except Exception:
            self.gicon.clear()
        self.gtitle.setText(_plain(name))
        _clear(self.body); self.tiles = []; self._secs = []
        badges = self._badges()
        # الأقسام تتوزّع على صفوف: كل صف يأخذ ما يكفيه من عرض اللوحة
        room = max(TILE_W * 4, self._maxw - 68); row = None; used = 0
        for sname, sitems in sections(items):
            w = len(sitems) * (TILE_W + 4) + 18
            if row is None or used + w > room:
                row = QHBoxLayout(); row.setSpacing(18); self.body.addLayout(row); row.addStretch(1); used = 0
            used += w + 18
            box = QWidget(); box.setStyleSheet("background:transparent"); bv = QVBoxLayout(box); bv.setContentsMargins(0, 6, 0, 0); bv.setSpacing(4)
            h = QLabel(T(sname)); h.setStyleSheet("color:%s;font-size:13.5px;font-weight:900;background:transparent;padding:0 4px 5px 4px;border-bottom:2px solid %s" % (
                ("#E9C46A", "#2A3A7A") if d else ("#8A6D1F", "#F1E7CC")))   # 100.39.1: عنوان المجموعة الذهبي كان 3.2:1 فوق الأبيض
            bv.addWidget(h); tr = QHBoxLayout(); tr.setSpacing(4)
            mine = []
            for key, title, ic, c1, c2 in sitems:
                sub = T(SECTIONS.get(key, ("", "", "", "", "", ""))[5]) if key in SECTIONS else ""
                t = Tile(key, T(title), sub, ic, c1, c2, badges.get(key, ""), ar=title)   # 100.39.1: الاسم كان يطلع عربي بالواجهة الإنجليزية
                t.clicked.connect(lambda _=False, k=key: self._open(k)); self.tiles.append(t); mine.append(t); tr.addWidget(t)
            tr.addStretch(1); bv.addLayout(tr); bv.addStretch(1); row.insertWidget(row.count() - 1, box, 0, Qt.AlignTop); self._secs.append((box, mine))
        th = min(TILE_H_MAX, max([TILE_H] + [t.need_h() for t in self.tiles]))   # 100.39.1: كل البلاطات بنفس الطول، على قد أطول نص
        for t in self.tiles:
            t.setFixedHeight(th)
        self._footer(gi, items)
        self.q.clear()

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

    def _footer(self, gi, items):
        _clear(self.foot)
        keys = [x[0] for x in items]; d = _dark()
        acts = []
        if "employees" in keys:
            acts += [(T("إضافة موظف"), lambda: self._run("employees", "on_add")), (T("استيراد من Excel"), lambda: self._run("employees", "on_import_xlsx"))]
        if "reports" in keys or "leaves" in keys:
            acts += [(T("حضور اليوم"), lambda: self._open("liveboard" if self.win.can_sec("liveboard") else "reports")),
                     (T("مين إجازة بكرة؟"), lambda: (self.close(), self.win.notify.open_panel() if hasattr(self.win, "notify") else None))]
        if "payroll" in keys:
            acts += [(T("إقفال رواتب الشهر"), lambda: self._open("payclose")), (T("كشف حساب الموظفين"), lambda: self._open("ledger"))]
        if "devices" in keys:
            acts += [(T("ربط جوال جديد"), lambda: self._open("emplink")), (T("سحب البصمات الآن"), lambda: (self.close(), self.win._pull_now()))]
        if "users" in keys:
            acts += [(T("مستخدم جديد"), lambda: self._run("users", "on_add")), (T("نسخة احتياطية الآن"), lambda: self._open("backup"))]
        if "settings" in keys:
            acts += [(T("مركز الإعدادات"), lambda: self._open("settings")), (T("فحص النظام"), lambda: self._open("health"))]
        acts.append((T("بحث سريع"), lambda: (self.close(), self.win._open_search())))
        for k, (txt, fn) in enumerate(acts[:4]):
            b = QPushButton(txt); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(42); b.clicked.connect(fn); b.setObjectName("nqa%d" % k)
            b.setStyleSheet(("QPushButton#nqa0{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none;border-radius:13px;padding:0 20px;font-weight:900;font-size:14px}"
                             "QPushButton#nqa0:hover{background:#F3D98B}"
                             if k == 0 else "QPushButton#nqa%d{background:%s;color:%s;border:1.5px solid %s;border-radius:13px;padding:0 18px;font-weight:800;font-size:14px}"
                             "QPushButton#nqa%d:hover{border-color:#C99A2E}" % ((k,) + (("#0B1430", "#E2E8F0", "#33447F") if d else ("#FFFFFF", "#1A2240", "#E6DCC3")) + (k,))))
            self.foot.addWidget(b)
        self.foot.addStretch()
        hint = QLabel("Esc " + T("للإغلاق") + " · Alt+1…%d " % len(self.tabs) + T("للمجموعات") + " · Enter " + T("للفتح"))
        hint.setStyleSheet("color:%s;font-weight:700;font-size:12px;background:transparent" % ("#94A3B8" if d else "#636A84")); self.foot.addWidget(hint)   # 100.39.1: تلميح الاختصارات كان باهت بالوضعين

    # ---------------------------------------------------------------- تفاعل
    def _filter(self, text):
        q = (text or "").strip().casefold()
        for t in self.tiles:
            t.setVisible(not q or q in t.title_.casefold() or q in t.key or q in t.ar_title.casefold())
        for box, mine in getattr(self, "_secs", []):
            box.setVisible(any(not t.isHidden() for t in mine))

    def _enter(self):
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
            return                                       # الاختصار ما بيتخطّى منع العملية بالقسم
        if fn:
            QTimer.singleShot(50, fn)

    def closeEvent(self, e):
        d = getattr(self, "_dim", None)
        if d is not None:
            self._dim = None
            try:
                d.hide(); d.deleteLater()
            except RuntimeError:
                pass
        super().closeEvent(e)

    def hideEvent(self, e):
        d = getattr(self, "_dim", None)
        if d is not None:
            try:
                d.hide()
            except RuntimeError:
                pass
        super().hideEvent(e)

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape:
            return self.close()
        if e.modifiers() & Qt.AltModifier and Qt.Key_1 <= e.key() <= Qt.Key_9:
            k = e.key() - Qt.Key_1
            if k < len(self.tabs):
                return self.show_group(k)
        super().keyPressEvent(e)

    def show_under(self, anchor, bar):
        """تحت شريط المجموعات، بالنص، وعرضها على قد محتواها (حتى عرض الشاشة)؛ بحركة نزول ناعمة."""
        scr = (anchor.screen() or QApplication.primaryScreen()).availableGeometry()
        self._maxw = min(1720, scr.width() - 40)
        self.setMinimumSize(0, 0); self.setMaximumSize(16777215, 16777215)
        self.show_group(self.gi); self.layout().activate(); self.adjustSize()
        gp = bar.mapToGlobal(QPoint(0, bar.height())); cx = bar.mapToGlobal(QPoint(bar.width() // 2, 0)).x()
        room = scr.bottom() - (gp.y() - 8) - 10
        w = min(max(self.sizeHint().width(), 760), self._maxw); h = min(self.sizeHint().height(), room); self.resize(w, h)
        x = max(scr.left() + 20, min(cx - w // 2, scr.right() - w - 20)); y = gp.y() - 8
        ax = anchor.mapToGlobal(QPoint(anchor.width() // 2, 0)).x() - x; self._arrow_x = max(60, min(w - 60, ax))
        try:                                                  # تعتيم خفيف للشاشة تحت القائمة حتى تبرز
            host = self.win.centralWidget(); top = bar.mapTo(host, QPoint(0, bar.height())).y() + 4
            self._dim = QWidget(host); self._dim.setAttribute(Qt.WA_TransparentForMouseEvents); self._dim.setStyleSheet("background:rgba(10,16,40,%d)" % (90 if _dark() else 56))
            self._dim.setGeometry(0, top, host.width(), host.height() - top); self._dim.show()
        except Exception:
            self._dim = None
        self.setWindowOpacity(0.0); self.move(x, y - 12); self.show(); self.raise_(); self.activateWindow(); self.q.setFocus()
        a1 = QPropertyAnimation(self, b"windowOpacity", self); a1.setDuration(160); a1.setStartValue(0.0); a1.setEndValue(1.0); a1.setEasingCurve(QEasingCurve.OutCubic)
        a2 = QPropertyAnimation(self, b"pos", self); a2.setDuration(200); a2.setStartValue(QPoint(x, y - 12)); a2.setEndValue(QPoint(x, y)); a2.setEasingCurve(QEasingCurve.OutCubic)
        a1.start(); a2.start(); self._anims = (a1, a2)


NEW_KEYS = ("ledger", "raises", "payclose", "paycost", "overtime", "discipline", "changes")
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

