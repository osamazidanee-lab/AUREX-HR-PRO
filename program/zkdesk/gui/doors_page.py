"""101: صفحة «الأبواب والتحكم بالدخول»: شريط مؤشرات، بطاقة لكل باب برسمة تبيّن حالته (مغلق، مفتوح، مفتوح دائماً،
خلل، غير متصل) مع أزرار فتح الباب والإبقاء مفتوحاً والقفل وفحص الاتصال، وسجل حركات الأبواب المباشر بجانبها.
كل اتصال بالأجهزة يتم بخيط خلفي (pages.run_bg) فلا تتجمد الواجهة، وحالة الأبواب تتحدث كل 15 ثانية والصفحة ظاهرة."""
from concurrent.futures import ThreadPoolExecutor

from PySide6.QtCore import QByteArray, QPointF, QRectF, Qt
from PySide6.QtGui import QBrush, QColor, QFont, QLinearGradient, QPainter, QPen, QPixmap, QPolygonF
from PySide6.QtSvg import QSvgRenderer
from PySide6.QtWidgets import (QDialog, QDialogButtonBox, QFrame, QGridLayout, QHBoxLayout, QLabel, QMenu, QPushButton,
                               QSizePolicy, QToolButton, QVBoxLayout, QWidget)

from .. import doors
from ..i18n import T
from . import design2, fonts, pages, theme, uikit
from .pages import Page, ask, card, icon_btn, say

REFRESH_MS = 15000
MAX_EVENTS = 30

# لون كل حالة: (أساسي، خلفية فاتحة)
STATE_COLORS = {"closed": ("#2563EB", "#EFF6FF"), "open": ("#059669", "#ECFDF5"), "held": ("#EA580C", "#FFF7ED"),
                "forced": ("#E11D48", "#FFF1F2"), "offline": ("#94A3B8", "#F1F5F9"), "unknown": ("#64748B", "#F8FAFC")}
STATE_BADGE = {"closed": "lock", "open": "check", "held": "timer", "forced": "alert", "offline": "x", "unknown": None}
BRAND_COLORS = {"hikvision": ("#B91C1C", "#FEF2F2"), "dahua": ("#1D4ED8", "#EFF6FF"), "zkteco": ("#047857", "#ECFDF5")}

# أيقونات خطية إضافية لطرق الدخول (نفس أسلوب design2)
_EXTRA = {
    "face": '<path d="M4 8V6a2 2 0 012-2h2M16 4h2a2 2 0 012 2v2M20 16v2a2 2 0 01-2 2h-2M8 20H6a2 2 0 01-2-2v-2"/>'
            '<path d="M9 10h.01M15 10h.01"/><path d="M9.5 15a3.5 3.5 0 005 0"/>',
    "palm": '<path d="M7 11V6a1.5 1.5 0 013 0v4"/><path d="M10 10V4.5a1.5 1.5 0 013 0V10"/><path d="M13 10V5.5a1.5 1.5 0 013 0V11"/>'
            '<path d="M16 11V8.5a1.5 1.5 0 013 0V14a7 7 0 01-7 7h-1a6 6 0 01-4.6-2.2L4 15.5a1.6 1.6 0 012.4-2L8 15V11"/>',
    "qr": '<rect x="3" y="3" width="7" height="7" rx="1"/><rect x="14" y="3" width="7" height="7" rx="1"/><rect x="3" y="14" width="7" height="7" rx="1"/>'
          '<path d="M14 14h3v3h-3zM20 14v.01M14 20h.01M17 20h4v-3"/>',
    "remote": '<rect x="7" y="2" width="10" height="20" rx="2.5"/><path d="M11 18h2"/><path d="M10 7l2-2 2 2M12 5v6"/>',
}
METHOD_ICON = {"face": "face", "finger": "finger", "palm": "palm", "card": "card", "pin": "lock", "qr": "qr", "remote": "remote"}
_PIX = {}


def line_icon(name, size, color):
    """أيقونة خطية من design2 أو من الأيقونات الإضافية هنا."""
    if name not in _EXTRA:
        return design2.pix(name, size, color)
    key = (name, size, color)
    pm = _PIX.get(key)
    if pm is None:
        svg = ('<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 24 24"><g fill="none" stroke="%s" stroke-width="1.8" '
               'stroke-linecap="round" stroke-linejoin="round">%s</g></svg>') % (color, _EXTRA[name])
        n = int(size * 2); pm = QPixmap(n, n); pm.fill(Qt.transparent)
        p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
        QSvgRenderer(QByteArray(svg.encode("utf-8"))).render(p, QRectF(0, 0, n, n)); p.end()
        pm.setDevicePixelRatio(2.0); _PIX[key] = pm
    return pm


class DoorArt(QWidget):
    """رسمة الباب حسب حالته: مغلق (أزرق مع قفل)، مفتوح (أخضر مع علامة صح)، مفتوح دائماً (برتقالي مع ساعة)،
    خلل (أحمر مع تحذير)، غير متصل (رمادي)."""

    def __init__(self, state="unknown", parent=None, w=104, h=124):
        super().__init__(parent); self.state = state; self.setFixedSize(w, h)

    def set_state(self, state):
        if state != self.state:
            self.state = state; self.update()

    def paintEvent(self, e):
        st = self.state if self.state in STATE_COLORS else "unknown"
        col, bg = (QColor(x) for x in STATE_COLORS[st])
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        W, H = self.width(), self.height()
        # الخلفية
        p.setPen(Qt.NoPen); p.setBrush(bg); p.drawRoundedRect(QRectF(1, 1, W - 2, H - 2), 18, 18)
        # الأرضية
        p.setBrush(QColor(col.red(), col.green(), col.blue(), 40)); p.drawRoundedRect(QRectF(10, H - 16, W - 20, 6), 3, 3)
        # إطار الباب
        fr = QRectF(W * .22, H * .12, W * .56, H * .74)
        pen = QPen(QColor("#334155") if st != "offline" else QColor("#94A3B8"), 3)
        if st == "offline":
            pen.setStyle(Qt.DashLine)
        p.setPen(pen); p.setBrush(QColor("#0F172A") if st in ("open", "held", "forced") else QColor("#E2E8F0"))
        p.drawRoundedRect(fr, 4, 4)
        # ضلفة الباب
        g = QLinearGradient(fr.topLeft(), fr.bottomRight())
        g.setColorAt(0, col.lighter(125)); g.setColorAt(1, col.darker(115))
        p.setPen(QPen(col.darker(140), 1.5)); p.setBrush(QBrush(g))
        if st in ("open", "held"):
            # الضلفة مفتوحة للداخل: شبه منحرف عند حافة الإطار
            x0, y0, y1 = fr.left(), fr.top(), fr.bottom()
            leaf = QPolygonF([QPointF(x0, y0), QPointF(x0 + fr.width() * .42, y0 + 9), QPointF(x0 + fr.width() * .42, y1 - 9), QPointF(x0, y1)])
            p.drawPolygon(leaf)
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 255, 255, 60))
            p.drawPolygon(QPolygonF([QPointF(fr.right() - 4, y1 - 2), QPointF(fr.right() + 10, H - 12), QPointF(x0 + fr.width() * .42, H - 12), QPointF(x0 + fr.width() * .42, y1 - 9)]))
            p.setBrush(QColor("#F8FAFC")); p.drawEllipse(QPointF(x0 + fr.width() * .34, (y0 + y1) / 2), 2.4, 2.4)
        elif st == "forced":
            # الضلفة مواربة ومائلة
            x0, y0, y1 = fr.left(), fr.top(), fr.bottom()
            leaf = QPolygonF([QPointF(x0, y0), QPointF(fr.right() - 12, y0 + 4), QPointF(fr.right() - 12, y1 - 4), QPointF(x0, y1)])
            p.drawPolygon(leaf)
            p.setPen(QPen(QColor("#FFFFFF"), 2)); p.drawLine(QPointF(fr.right() - 6, y0 + 14), QPointF(fr.right() - 2, y0 + 24))
            p.drawLine(QPointF(fr.right() - 2, y0 + 24), QPointF(fr.right() - 7, y0 + 32))
        else:
            leaf = fr.adjusted(3, 3, -3, -3); p.drawRoundedRect(leaf, 3, 3)
            p.setPen(QPen(QColor(255, 255, 255, 70), 1.2)); p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(leaf.adjusted(6, 7, -6, -leaf.height() * .55), 2, 2)
            p.drawRoundedRect(leaf.adjusted(6, leaf.height() * .52, -6, -7), 2, 2)
            p.setPen(Qt.NoPen); p.setBrush(QColor("#F8FAFC")); p.drawEllipse(QPointF(leaf.right() - 7, leaf.center().y()), 2.6, 2.6)
        # شارة الحالة
        ic = STATE_BADGE.get(st)
        r = 15; cx, cy = W - 20, 22
        p.setPen(QPen(QColor("#FFFFFF"), 2.5)); p.setBrush(col); p.drawEllipse(QPointF(cx, cy), r, r)
        if ic:
            pm = design2.pix(ic, 16, "#ffffff", 2.2)
            p.drawPixmap(QRectF(cx - 8, cy - 8, 16, 16), pm, QRectF(0, 0, pm.width(), pm.height()))
        else:
            f = QFont(fonts.family(), 11); f.setBold(True); p.setFont(f); p.setPen(QColor("#FFFFFF"))
            p.drawText(QRectF(cx - r, cy - r, 2 * r, 2 * r), Qt.AlignCenter, "?")
        p.end()


def _pill(text, fg, bg):
    lb = QLabel(T(text)); lb.setStyleSheet("background:%s;color:%s;border-radius:9px;padding:2px 10px;font-weight:800;font-size:11px" % (bg, fg))
    lb.setSizePolicy(QSizePolicy.Maximum, QSizePolicy.Fixed)
    return lb


class DoorCard(QFrame):
    """بطاقة باب واحد على جهاز (جهاز قد يتحكم بأكثر من باب)."""

    def __init__(self, page, dev, door=1):
        super().__init__(); self.page, self.dev, self.door = page, dev, door
        self.state = {"online": True, "state": "unknown", "detail": "جارٍ فحص حالة الباب…"}
        self.setObjectName("panel"); self.setStyleSheet(uikit.PANEL_QSS)
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(8)
        top = QHBoxLayout(); top.setSpacing(12)
        self.art = DoorArt("unknown"); top.addWidget(self.art)
        col = QVBoxLayout(); col.setSpacing(3)
        name = doors.dev_label(dev) + (("  ·  %s %d" % (T("باب"), door)) if page.door_total(dev) > 1 else "")
        self.name = QLabel(name); self.name.setStyleSheet("font-size:16px;font-weight:900;color:#0B1B3F"); col.addWidget(self.name)
        loc = QLabel("%s  ·  %s" % (T("العنوان"), dev.get("ip") or "")); loc.setStyleSheet("color:#475569;font-size:12px"); col.addWidget(loc)
        b = doors.brand_of(dev); fg, bg = BRAND_COLORS[b]
        row = QHBoxLayout(); row.setSpacing(6); row.addWidget(_pill(doors.BRAND_NAMES[b], fg, bg))
        self.pill = _pill("", "#475569", "#F1F5F9"); row.addWidget(self.pill); row.addStretch(); col.addLayout(row)
        self.detail = QLabel(""); self.detail.setWordWrap(True); self.detail.setStyleSheet("color:#64748B;font-size:11px"); col.addWidget(self.detail)
        col.addStretch(); top.addLayout(col, 1); v.addLayout(top)
        self.msg = QLabel(""); self.msg.setWordWrap(True); self.msg.hide(); v.addWidget(self.msg)
        btns = QHBoxLayout(); btns.setSpacing(6)
        self.b_open = icon_btn("فتح الباب", lambda: page.do_action(self, "open"), "key", None, None, primary=True)
        self.b_hold = icon_btn("إبقاء مفتوح", lambda: page.do_action(self, "always_open"), "pending", None, None)
        self.b_lock = icon_btn("قفل", lambda: page.do_action(self, "close"), "lock", None, None)
        self.b_more = QToolButton(); self.b_more.setText("..."); self.b_more.setToolTip(T("أوامر أخرى"))
        self.b_more.setPopupMode(QToolButton.InstantPopup); self.b_more.setCursor(Qt.PointingHandCursor)
        m = QMenu(self.b_more)
        m.addAction(T("قفل دائم"), lambda: page.do_action(self, "always_closed"))
        m.addAction(T("إعادة الباب للوضع العادي"), lambda: page.do_action(self, "normal"))
        self.b_more.setMenu(m)
        self.b_retry = icon_btn("إعادة الاتصال", lambda: page.reconnect(self), "refresh", None, None)
        for w in (self.b_open, self.b_hold, self.b_lock, self.b_retry):
            w.setMinimumHeight(34); btns.addWidget(w)
        btns.addWidget(self.b_more); v.addLayout(btns)
        self.b_test = icon_btn("فحص الاتصال", lambda: page.run_test(self), "shield", None, None)
        self.b_test.setMinimumHeight(30); v.addWidget(self.b_test)
        self.set_status(self.state)

    def key(self):
        return (self.dev.get("id"), self.door)

    def set_status(self, st):
        self.state = st or self.state
        s = self.state.get("state") or "unknown"
        if not self.state.get("online"):
            s = "offline"
        self.art.set_state(s)
        fg, bg = STATE_COLORS.get(s, STATE_COLORS["unknown"])
        self.pill.setText(T(doors.STATES.get(s, ""))); self.pill.setStyleSheet(
            "background:%s;color:%s;border-radius:9px;padding:2px 10px;font-weight:800;font-size:11px" % (bg, fg))
        self.detail.setText(T(self.state.get("detail") or ""))
        offline = s == "offline"
        self.b_retry.setVisible(offline)
        zk = doors.brand_of(self.dev) == "zkteco"
        self.b_hold.setVisible(not zk); self.b_lock.setVisible(not zk); self.b_more.setVisible(not zk)
        self.set_busy(getattr(self, "_busy", False))

    def set_busy(self, busy):
        self._busy = busy
        offline = not self.state.get("online")
        allowed = self.page.can(doors.PERM)
        for w in (self.b_open, self.b_hold, self.b_lock, self.b_more):
            w.setEnabled(not busy and not offline and allowed)
            if not allowed:
                w.setToolTip(T(doors.MSG_DENIED))
        self.b_test.setEnabled(not busy); self.b_retry.setEnabled(not busy)

    def show_msg(self, text, ok=True):
        fg, bg = ("#047857", "#ECFDF5") if ok else ("#BE123C", "#FFF1F2")
        self.msg.setStyleSheet("background:%s;color:%s;border-radius:10px;padding:6px 10px;font-weight:700" % (bg, fg))
        self.msg.setText(T(text)); self.msg.setVisible(bool(text))


class EventRow(QFrame):
    def __init__(self, ev, i=0):
        super().__init__(); self.ev = ev
        self.setObjectName("evrow"); self.setStyleSheet("QFrame#evrow{background:#F8FAFC;border-radius:12px}QLabel{background:transparent}")
        h = QHBoxLayout(self); h.setContentsMargins(10, 6, 10, 6); h.setSpacing(8)
        meth = ev.get("method") or ""
        ic = QLabel()
        if meth:
            ic.setPixmap(line_icon(METHOD_ICON.get(meth, "door"), 22, "#1E3A8A"))
        else:
            ic.setPixmap(uikit.avatar(ev.get("name") or "?", i, 14).pixmap(28, 28))
        h.addWidget(ic)
        col = QVBoxLayout(); col.setSpacing(0)
        nm = QLabel(ev.get("name") or ""); nm.setStyleSheet("font-weight:800;color:#0B1B3F"); col.addWidget(nm)
        bits = [ev.get("device") or ""]
        if ev.get("kind") == "remote":
            bits.append(T(ev.get("action") or ""))
        if ev.get("method_ar"):
            bits.append(T(ev["method_ar"]))
        sub = QLabel("  ·  ".join(b for b in bits if b)); sub.setStyleSheet("color:#64748B;font-size:11px"); col.addWidget(sub)
        if not ev.get("ok") and ev.get("msg"):
            er = QLabel(T(ev["msg"])); er.setWordWrap(True); er.setStyleSheet("color:#BE123C;font-size:11px"); col.addWidget(er)
        h.addLayout(col, 1)
        tag, fg, bg = (("مرفوض", "#BE123C", "#FFF1F2") if not ev.get("ok") else
                       ("فتح عن بُعد", "#1D4ED8", "#EFF6FF") if ev.get("kind") == "remote" else ("دخول", "#047857", "#ECFDF5"))
        rc = QVBoxLayout(); rc.setSpacing(2); rc.addWidget(_pill(tag, fg, bg), 0, Qt.AlignCenter)
        tm = QLabel(str(ev.get("ts") or "")[11:16]); tm.setAlignment(Qt.AlignCenter); tm.setStyleSheet("color:#64748B;font-size:11px"); rc.addWidget(tm)
        h.addLayout(rc)


class TestDialog(QDialog):
    """نتيجة فحص الاتصال خطوة بخطوة."""

    def __init__(self, parent, title, steps):
        super().__init__(parent); self.setWindowTitle(T("فحص الاتصال")); self.setMinimumWidth(460)
        v = QVBoxLayout(self); v.setSpacing(8)
        t = QLabel(T(title)); t.setStyleSheet("font-size:15px;font-weight:900"); v.addWidget(t)
        for name, ok, msg in steps:
            f = QFrame(); f.setObjectName("step"); fg, bg = ("#047857", "#ECFDF5") if ok else ("#BE123C", "#FFF1F2")
            f.setStyleSheet("QFrame#step{background:%s;border-radius:10px}QLabel{background:transparent}" % bg)
            h = QHBoxLayout(f); h.setContentsMargins(10, 6, 10, 6)
            ic = QLabel(); ic.setPixmap(design2.pix("check" if ok else "alert", 18, fg, 2.2)); h.addWidget(ic)
            c = QVBoxLayout(); c.setSpacing(0)
            a = QLabel(T(name)); a.setStyleSheet("font-weight:800;color:%s" % fg); c.addWidget(a)
            b = QLabel(T(msg)); b.setWordWrap(True); b.setStyleSheet("color:#334155"); c.addWidget(b)
            h.addLayout(c, 1); v.addWidget(f)
        bb = QDialogButtonBox(QDialogButtonBox.Close); bb.rejected.connect(self.reject); pages.ar(bb); v.addWidget(bb)


class DoorsPage(Page):
    """الأبواب والتحكم بالدخول."""

    def __init__(self, repo, lc):
        super().__init__(repo, lc, "الأبواب والتحكم بالدخول",
                         "فتح الأبواب عن بُعد ومتابعة حالتها ومن دخل اليوم، لأجهزة Hikvision وDahua وZKTeco")
        self._title = "الأبواب والتحكم بالدخول"
        self.devs, self.cards, self.events, self._busy, self._st_busy = [], {}, [], False, False
        self.last_test = None
        self._head.setStyleSheet("QFrame#pagehead{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0F172A,stop:.55 #1E3A8A,stop:1 #0E7490);border:none;border-radius:22px}"
                                 "QPushButton#herobtn2{background:#fff;color:#0B1B3F;border:none;border-radius:12px;padding:0 16px;font-weight:900}")
        b = QPushButton(T("تحديث الآن")); b.setObjectName("herobtn2"); b.setMinimumHeight(38); b.setCursor(Qt.PointingHandCursor)
        b.clicked.connect(self.refresh); self._head.layout().addWidget(b)
        # شريط المؤشرات
        kp = QHBoxLayout(); kp.setSpacing(10)
        self.k_online = card("0", T("أبواب متصلة"), "#2563EB", "device")
        self.k_open = card("0", T("مفتوحة الآن"), "#059669", "check")
        self.k_in = card("0", T("دخول اليوم"), "#0E7490", "emp")
        self.k_denied = card("0", T("محاولات مرفوضة"), "#E11D48", "ban")
        self.k_off = card("0", T("غير متصل"), "#64748B", "power")
        for k in (self.k_online, self.k_open, self.k_in, self.k_denied, self.k_off):
            kp.addWidget(k, 1)
        self.v.addLayout(kp)
        # طرق فتح الباب
        mp = uikit.panel("طرق فتح الباب", "تعمل حسب ما يدعمه كل جهاز")
        mr = QHBoxLayout(); mr.setSpacing(8)
        for k, ar_ in doors.METHODS.items():
            f = QFrame(); f.setObjectName("meth"); f.setStyleSheet("QFrame#meth{background:#F1F5FF;border-radius:12px}QLabel{background:transparent}")
            h = QHBoxLayout(f); h.setContentsMargins(10, 5, 10, 5); h.setSpacing(6)
            il = QLabel(); il.setPixmap(line_icon(METHOD_ICON[k], 20, "#1E3A8A")); h.addWidget(il)
            tl = QLabel(T(ar_)); tl.setStyleSheet("font-weight:800;color:#1E3A8A"); h.addWidget(tl)
            mr.addWidget(f)
        mr.addStretch(); mp.body.addLayout(mr); self.v.addWidget(mp)
        self.hint = QLabel(""); self.hint.setWordWrap(True); self.hint.setObjectName("hint"); self.hint.hide(); self.v.addWidget(self.hint)
        # البطاقات + السجل
        body = QHBoxLayout(); body.setSpacing(14)
        left = QWidget(); self.grid = QGridLayout(left); self.grid.setContentsMargins(0, 0, 0, 0); self.grid.setSpacing(12)
        body.addWidget(left, 3)
        self.logp = uikit.panel("سجل الأبواب المباشر", "يتحدّث كل 15 ثانية"); self.logp.setMinimumWidth(320)
        self.logp.sub.setStyleSheet("color:#047857;font-weight:800;font-size:11px")
        self.logv = QVBoxLayout(); self.logv.setSpacing(6); self.logp.body.addLayout(self.logv); self.logp.body.addStretch()
        body.addWidget(self.logp, 2, Qt.AlignTop)
        self.v.addLayout(body); self.v.addStretch()
        self._timer = theme.vis_timer(self, REFRESH_MS, self.refresh_status)
        self.refresh()

    # ------------------------------------------------------------ بيانات
    def door_total(self, dev):
        return self._counts.get(dev.get("id"), 1) if hasattr(self, "_counts") else 1

    def _load_db(self):
        devs = doors.door_devices(self.repo)
        counts = {d.get("id"): doors.door_count(self.repo, d) for d in devs}
        return devs, counts, doors.today_events(self.repo, MAX_EVENTS)

    def refresh(self):
        """يقرأ الأجهزة والسجل من القاعدة (خيط خلفي)، ثم يفحص حالة الأبواب من الأجهزة (خيط خلفي آخر)."""
        if self._busy:
            return
        self._busy = True

        def done(res, err):
            self._busy = False
            if err or res is None:
                return
            self.devs, self._counts, self.events = res
            self._build_cards(); self._paint_events(); self._paint_kpis()
            self.refresh_status()
        pages.run_bg(self, self._load_db, done)

    def _targets(self):
        return [(c.dev, c.door, c.key()) for c in self.cards.values()]

    def refresh_status(self, only=None):
        """حالة كل الأبواب بالتوازي (مهلة 5 ثوانٍ لكل جهاز)، بخيط خلفي."""
        if self._st_busy and only is None:
            return
        targets = [t for t in self._targets() if only is None or t[2] == only]
        if not targets:
            return
        if only is None:
            self._st_busy = True

        def work():
            def one(t):
                return t[2], doors.status(t[0], t[1])
            with ThreadPoolExecutor(max_workers=min(8, len(targets))) as ex:
                res = dict(ex.map(one, targets))
            return res, (doors.today_events(self.repo, MAX_EVENTS) if only is None else None)

        def done(res, err):
            if only is None:
                self._st_busy = False
            if err or res is None:
                return
            sts, evs = res
            for k, st in sts.items():
                c = self.cards.get(k)
                if c is not None:
                    c.set_status(st)
            if evs is not None:
                self.events = evs; self._paint_events()
            self._paint_kpis()
        pages.run_bg(self, work, done)

    # ------------------------------------------------------------ رسم
    def _clear(self, lay):
        while lay.count():
            it = lay.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()

    def _build_cards(self):
        keys = [(d.get("id"), n) for d in self.devs for n in range(1, self.door_total(d) + 1)]
        if keys and keys == list(self.cards):
            for c in self.cards.values():                  # نفس الأبواب: تحديث بيانات الجهاز فقط
                c.dev = next((d for d in self.devs if d.get("id") == c.dev.get("id")), c.dev)
            return
        self._clear(self.grid); self.cards = {}
        if not self.devs:
            self.hint.setText(T("لا يوجد جهاز تحكم بالأبواب حتى الآن. لإضافة باب: افتح «أجهزة البصمة» ثم أضف الجهاز أو عدّله "
                                "واختر الغرض «فتح أبواب فقط»، أو اختر الماركة Dahua."))
            self.hint.show(); return
        self.hint.hide()
        cols = 2
        for i, (did, n) in enumerate(keys):
            dev = next(d for d in self.devs if d.get("id") == did)
            c = DoorCard(self, dev, n); self.cards[(did, n)] = c
            self.grid.addWidget(c, i // cols, i % cols)
        theme_restyle = getattr(theme, "restyle_tree", None)
        if callable(theme_restyle):
            try:
                theme_restyle(self.grid.parentWidget())
            except Exception:
                pass

    def _paint_events(self):
        self._clear(self.logv)
        if not self.events:
            lb = QLabel(T("لا توجد حركات على الأبواب اليوم بعد.")); lb.setStyleSheet("color:#64748B"); self.logv.addWidget(lb); return
        for i, ev in enumerate(self.events[:MAX_EVENTS]):
            self.logv.addWidget(EventRow(ev, i))

    def _paint_kpis(self):
        sts = [c.state for c in self.cards.values()]
        s = doors.summary(sts, self.events)
        self.k_online.big.setText(str(s["online"])); self.k_open.big.setText(str(s["open"]))
        self.k_in.big.setText(str(s["entries"])); self.k_denied.big.setText(str(s["denied"])); self.k_off.big.setText(str(s["offline"]))

    # ------------------------------------------------------------ أوامر
    CONFIRM = {"always_open": "سيبقى الباب «%s» مفتوحاً لأي شخص حتى تعيده للوضع العادي. هل تريد المتابعة؟",
               "always_closed": "سيبقى الباب «%s» مقفلاً ولن يُفتح بالبصمة أو الوجه أو الكرت حتى تعيده للوضع العادي. هل تريد المتابعة؟"}

    def do_action(self, c, mode):
        if not self.need(doors.PERM):
            return
        if mode in self.CONFIRM and not ask(self, T(self.CONFIRM[mode]) % doors.dev_label(c.dev)):
            return
        c.set_busy(True); c.show_msg(T("جارٍ إرسال الأمر إلى الجهاز…"), True)
        dev, door, user = c.dev, c.door, self.username

        def work():
            if mode == "open":
                return doors.open_door(dev, door, repo=self.repo, user=user)
            return doors.set_mode(dev, mode, door, repo=self.repo, user=user)

        def done(res, err):
            try:
                c.set_busy(False)
            except RuntimeError:                       # البطاقة أُعيد بناؤها
                return
            res = res or {"ok": False, "msg": doors.friendly(err) if err else ""}
            c.show_msg(res.get("msg") or "", bool(res.get("ok")))
            if not res.get("ok"):
                say(self, res.get("msg") or "", True, "الأبواب")
            self.refresh_status(only=c.key())
            self._reload_events()
        pages.run_bg(self, work, done)

    def _reload_events(self):
        def done(res, err):
            if err or res is None:
                return
            self.events = res; self._paint_events(); self._paint_kpis()
        pages.run_bg(self, lambda: doors.today_events(self.repo, MAX_EVENTS), done)

    def reconnect(self, c):
        c.set_status({"online": True, "state": "unknown", "detail": "جارٍ إعادة الاتصال بالجهاز…"})
        self.refresh_status(only=c.key())

    def run_test(self, c):
        c.set_busy(True)
        dev, door = c.dev, c.door

        def done(res, err):
            try:
                c.set_busy(False)
            except RuntimeError:
                return
            steps = res or [("تسجيل الدخول للجهاز", False, doors.friendly(err) if err else "")]
            self.last_test = steps
            ok = all(s[1] for s in steps)
            c.show_msg("نجح فحص الاتصال." if ok else "يوجد خلل في الاتصال، راجع تفاصيل الفحص.", ok)
            if pages.SYNC:
                return
            TestDialog(self, "%s: %s" % (T("فحص الاتصال"), doors.dev_label(dev)), steps).exec()
        pages.run_bg(self, lambda: doors.test(dev, door), done)
