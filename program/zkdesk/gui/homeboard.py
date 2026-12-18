"""100.41.0 — قطع الرئيسية الجديدة: أيقونات الاختصار (مع المجلدات والأرقام الصغيرة)، أدوات المعرض، اللوحة الحرّة،
ونافذة «صمّم أيقونة اختصار». كل شيء بنفس بطاقات الرئيسية وألوانها وأيقوناتها الخطية (لا إيموجي)، وللوضعين الفاتح والليلي.
البيانات الثقيلة تُحمَّل بخيط خلفي (pages.run_bg) فقط، والأداة المخفية لا تُحمَّل أبداً."""
import time

from PySide6.QtCore import QPoint, QPointF, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QLinearGradient, QPainter, QPen
from PySide6.QtWidgets import (QButtonGroup, QComboBox, QDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLayout, QLineEdit,
                               QPlainTextEdit, QPushButton, QSizePolicy, QVBoxLayout, QWidget)

from .. import homeboards, homecustom, homewidgets
from ..i18n import T
from . import design2, fonts, theme
from .homecards import Card, ElideLabel, VizView

NAVY = "#0B1430"


def _dark():
    return bool(getattr(theme, "DARK", False))


def _font(px, bold=True):
    f = QFont(fonts.family()); f.setPixelSize(int(px)); f.setBold(bold); return f


# ======================================================================= أيقونة الاختصار
def paint_icon_box(p, r, spec, round_=True):
    """مربع/دائرة ملوّن بتدرّج خفيف ورمز أبيض بالمنتصف."""
    c = QColor(spec.get("color") or "#10B981")
    g = QLinearGradient(r.topLeft(), r.bottomRight()); g.setColorAt(0, c.lighter(118)); g.setColorAt(1, c)
    p.setPen(Qt.NoPen); p.setBrush(g)
    if spec.get("shape") == "circle":
        p.drawEllipse(r)
    else:
        p.drawRoundedRect(r, r.width() * .28, r.width() * .28)
    fg = theme.solid(spec.get("color") or "#10B981", 3.0)[1]
    s = r.width() * .5; pm = design2.pix(spec.get("icon") or "star", s, fg, 2.0)
    p.drawPixmap(QRectF(r.center().x() - s / 2, r.center().y() - s / 2, s, s), pm, QRectF(pm.rect()))


def paint_badge(p, center, n):
    if not n:
        return
    t = str(n) if n < 100 else "99+"
    p.setFont(_font(10.5)); w = max(18.0, p.fontMetrics().horizontalAdvance(t) + 10.0)
    r = QRectF(center.x() - w / 2, center.y() - 9, w, 18)
    p.setPen(QPen(QColor("#FFFFFF"), 1.6)); p.setBrush(QColor("#E5484D")); p.drawRoundedRect(r, 9, 9)
    p.setPen(QColor("#FFFFFF")); p.drawText(r, Qt.AlignCenter, t)


class ShortcutTile(QWidget):
    """أيقونة واحدة (أو مجلد): مربع مدوّر / دائرة / بطاقة عريضة، بثلاثة مقاسات، ورقم صغير اختياري."""
    clicked = Signal(object)

    def __init__(self, spec, count=0, folder=None, dark=None):
        super().__init__(); self.spec, self.count, self.folder, self.dark = spec, int(count or 0), folder, dark
        self.setCursor(Qt.PointingHandCursor); self.setAttribute(Qt.WA_Hover)
        tip = spec.get("name") if folder is None else "%s (%d)" % (folder, len(spec.get("_items") or []))
        self.setToolTip(T(tip) + ("  ·  " + spec["key"] if spec.get("key") else ""))
        self.setSizePolicy(QSizePolicy.Preferred if self.wide else QSizePolicy.Fixed, QSizePolicy.Fixed)

    @property
    def wide(self):
        return self.spec.get("shape") == "wide"

    def _dk(self):
        return _dark() if self.dark is None else self.dark

    def label(self):
        return T(self.folder) if self.folder is not None else T(self.spec.get("name") or "")

    def sizeHint(self):
        from PySide6.QtGui import QFontMetrics
        px = homeboards.SC_PX.get(self.spec.get("size"), 52); fm = QFontMetrics(_font(12.5))
        if self.wide:
            return QSize(min(230, int(px * .8) + 30 + fm.horizontalAdvance(self.label())), px + 14)
        return QSize(max(px + 16, min(130, fm.horizontalAdvance(self.label()) + 10)), px + 28)

    def minimumSizeHint(self):
        s = self.sizeHint()
        return QSize(min(s.width(), 120 if self.wide else s.width()), s.height())

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); dk = self._dk()
        rtl = self.layoutDirection() == Qt.RightToLeft; px = homeboards.SC_PX.get(self.spec.get("size"), 52)
        ink = QColor("#E6EAF7" if dk else NAVY); hov = self.underMouse()
        if self.wide:
            r = QRectF(self.rect()).adjusted(1, 3, -1, -3)
            p.setPen(QPen(QColor("#26314F" if dk else "#E3E6EF"), 1)); p.setBrush(QColor("#16213F" if dk else "#FFFFFF"))
            if hov:
                p.setPen(QPen(QColor("#C99A2E"), 1.4))
            p.drawRoundedRect(r, 16, 16)
            s = px * .8; box = QRectF(r.right() - 10 - s if rtl else r.left() + 10, r.center().y() - s / 2, s, s)
            self._box(p, box)
            tr = QRectF(r.left() + 10, r.top(), r.width() - s - 30, r.height()) if rtl else QRectF(box.right() + 10, r.top(), r.width() - s - 30, r.height())
            p.setFont(_font(12.5 if px < 60 else 14)); p.setPen(ink)
            p.drawText(tr, int((Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter), p.fontMetrics().elidedText(self.label(), Qt.ElideRight, int(tr.width())))
            paint_badge(p, QPointF(r.left() + 12 if rtl else r.right() - 12, r.top() + 6), self.count)
        else:
            box = QRectF(self.width() / 2 - px / 2, 2, px, px)
            if hov:
                p.setPen(QPen(QColor("#C99A2E"), 2)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(box.adjusted(-3, -3, 3, 3), px * .3, px * .3)
            self._box(p, box)
            p.setFont(_font(11.5 if px < 60 else 12.5)); p.setPen(ink)
            p.drawText(QRectF(0, px + 4, self.width(), 22), Qt.AlignHCenter | Qt.AlignTop, p.fontMetrics().elidedText(self.label(), Qt.ElideRight, self.width()))
            paint_badge(p, QPointF(box.left() + 4 if rtl else box.right() - 4, box.top() + 5), self.count)
        p.end()

    def _box(self, p, box):
        if self.folder is None:
            return paint_icon_box(p, box, self.spec)
        # مجلد: مربع فاتح فيه أول أربع أيقونات صغيرة
        dk = self._dk(); p.setPen(QPen(QColor("#334155" if dk else "#E3E6EF"), 1)); p.setBrush(QColor("#1E293B" if dk else "#F3F4F8"))
        if self.spec.get("shape") == "circle":
            p.drawEllipse(box)
        else:
            p.drawRoundedRect(box, box.width() * .28, box.width() * .28)
        items = (self.spec.get("_items") or [])[:4]; m = box.width() * .14; cell = (box.width() - 3 * m) / 2
        for k, it in enumerate(items):
            rr = QRectF(box.left() + m + (k % 2) * (cell + m), box.top() + m + (k // 2) * (cell + m), cell, cell)
            paint_icon_box(p, rr, dict(it, shape="round"))

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton and self.rect().contains(e.position().toPoint()):
            self.clicked.emit(self)


class FolderPopup(QFrame):
    """نافذة صغيرة تفتح بالضغط على مجلد وفيها أيقوناته."""
    def __init__(self, anchor, name, items, counts, on_click):
        super().__init__(anchor.window(), Qt.Popup); self.setObjectName("scfolder")
        dk = _dark()
        self.setStyleSheet("QFrame#scfolder{background:%s;border:1.5px solid #C99A2E;border-radius:16px}QLabel{background:transparent;color:%s}"
                           % ("#0F172A" if dk else "#FFFFFF", "#F1F5F9" if dk else NAVY))
        v = QVBoxLayout(self); v.setContentsMargins(14, 10, 14, 12); v.setSpacing(8)
        t = QLabel(T(name)); t.setStyleSheet("font-size:14px;font-weight:900"); v.addWidget(t)
        g = QGridLayout(); g.setSpacing(10); v.addLayout(g)
        for k, it in enumerate(items):
            tile = ShortcutTile(dict(it, shape="round" if it.get("shape") == "wide" else it.get("shape")), counts.get(it.get("badge"), 0))
            tile.clicked.connect(lambda _t, s=it: (self.close(), on_click(s))); g.addWidget(tile, k // 4, k % 4)
        self.adjustSize()
        gp = anchor.mapToGlobal(QPoint(0, anchor.height() + 4)); self.move(gp)


class ShortcutBar(QFrame):
    """صف أيقونات الاختصار. بوضع التعديل يظهر مربّع «+ أضف أيقونة» منقّط بآخره."""
    activated = Signal(dict)
    add_clicked = Signal()

    def __init__(self):
        super().__init__(); self.setObjectName("scbar"); self.setStyleSheet("QFrame#scbar{background:transparent;border:none}")
        self.h = QHBoxLayout(self); self.h.setContentsMargins(0, 0, 0, 0); self.h.setSpacing(12)
        self.h.setSizeConstraint(QLayout.SetNoConstraint)        # الأيقونات الزائدة تختفي (resizeEvent) — ما بتوسّع الرئيسية أبداً
        self.items, self.counts, self.editing, self.tiles = [], {}, False, []
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Fixed); self.hide()

    def set_items(self, shortcuts, editing=None):
        self.items = [dict(s) for s in (shortcuts or [])]
        if editing is not None:
            self.editing = editing
        self._build()

    def set_counts(self, counts):
        self.counts = dict(counts or {})
        for t in self.tiles:
            if isinstance(t, ShortcutTile):
                t.count = sum(self.counts.get(i.get("badge"), 0) for i in t.spec["_items"]) if t.folder is not None else self.counts.get(t.spec.get("badge"), 0)
                t.update()

    def _build(self):
        while self.h.count():
            it = self.h.takeAt(0); w = it.widget()
            if w is not None:
                w.setParent(None); w.deleteLater()
        self.tiles = []
        wide_any = False
        for g in homeboards.groups({"shortcuts": self.items}):
            if g[0] == "one":
                t = ShortcutTile(g[1], self.counts.get(g[1].get("badge"), 0))
            else:
                first = g[2][0]
                t = ShortcutTile(dict(first, _items=g[2], name=g[1], id=first["id"]), sum(self.counts.get(i.get("badge"), 0) for i in g[2]), folder=g[1])
            t.clicked.connect(self._tile_clicked); wide_any = wide_any or t.wide
            self.h.addWidget(t, 1 if t.wide else 0); self.tiles.append(t)
        if self.editing:
            add = AddTile(wide_any); add.clicked.connect(self.add_clicked.emit); self.h.addWidget(add, 1 if wide_any else 0); self.tiles.append(add)
        if not wide_any:
            self.h.addStretch(1)
        self.setVisible(bool(self.items) or self.editing)
        self.setFixedHeight(max([t.sizeHint().height() for t in self.tiles] or [0]))

    def _tile_clicked(self, tile):
        if self.editing:
            return
        if tile.folder is not None:
            FolderPopup(tile, tile.folder, tile.spec["_items"], self.counts, self.activated.emit).show()
        else:
            self.activated.emit(tile.spec)

    def minimumSizeHint(self):
        return QSize(0, self.height() if self.isVisible() else 0)

    def tile_at(self, gpos):
        for t in self.tiles:
            if t.isVisible() and QRect(t.mapToGlobal(QPoint(0, 0)), t.size()).contains(gpos):
                return t
        return None

    def resizeEvent(self, e):
        """إذا ما اتّسعت كل الأيقونات بالعرض: تختفي الأخيرة (تبقى بمجلداتها/باللوحة) بدل أن تُقصّ نصوصها."""
        super().resizeEvent(e); room = self.width(); used = 0
        for t in self.tiles:
            need = t.minimumSizeHint().width() + self.h.spacing()
            used += need; t.setVisible(used <= room + self.h.spacing() or isinstance(t, AddTile))


class AddTile(QWidget):
    """مربّع منقّط «+ أضف أيقونة»."""
    clicked = Signal()

    def __init__(self, wide=True):
        super().__init__(); self.wide = wide; self.setCursor(Qt.PointingHandCursor); self.setToolTip(T("أضف أيقونة"))
        self.setSizePolicy(QSizePolicy.Preferred if wide else QSizePolicy.Fixed, QSizePolicy.Fixed)

    def sizeHint(self):
        return QSize(170, 66) if self.wide else QSize(84, 80)

    def minimumSizeHint(self):
        return QSize(120 if self.wide else 84, self.sizeHint().height())

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(2, 4, -2, -4)
        p.setPen(QPen(QColor("#9AA6C4"), 1.6, Qt.DashLine)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(r, 16, 16)
        p.setPen(QColor("#7A84A3"))
        if self.wide:
            p.setFont(_font(12.5)); p.drawText(r, Qt.AlignCenter, "+ " + T("أضف أيقونة"))
        else:
            p.setFont(_font(20)); p.drawText(QRectF(r.x(), r.y() + 4, r.width(), r.height() * 0.55), Qt.AlignCenter, "+")
            p.setFont(_font(10.5)); p.drawText(QRectF(r.x() + 2, r.y() + r.height() * 0.52, r.width() - 4, r.height() * 0.42), Qt.AlignCenter | Qt.TextWordWrap, T("أضف أيقونة"))
        p.end()

    def mouseReleaseEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.clicked.emit()


# ======================================================================= أدوات المعرض
class _RowsView(QWidget):
    """قائمة أسطر مرسومة (نص · قيمة) تختصر بـ«…» وتعرض «+N» إذا ما اتّسعت — بلا عشرات العناصر."""
    def __init__(self):
        super().__init__(); self.rows = []; self.empty = "لا شيء الآن ✓"; self.setMinimumHeight(40)
        self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Expanding)

    def set_rows(self, rows, empty=None):
        self.rows = list(rows or [])
        if empty:
            self.empty = empty
        self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); dk = _dark(); rtl = self.layoutDirection() == Qt.RightToLeft
        ink, mute = QColor("#E6EAF7" if dk else "#26314F"), QColor("#8F9BBF" if dk else "#7A84A3")
        line = QColor(255, 255, 255, 22) if dk else QColor("#EEF0F5")
        r = QRectF(self.rect()); rh = 26.0; n = max(1, int(r.height() // rh))
        if not self.rows:
            # 100.41.0 فحص الواجهة: الرسالة الطويلة («اعتماد الإضافي غير مفعّل…») بتلفّ لسطرين بدل ما تنقص من الطرفين
            p.setFont(_font(12, False)); p.setPen(mute); p.drawText(r.adjusted(6, 0, -6, 0), int(Qt.AlignCenter | Qt.TextWordWrap), T(self.empty)); p.end(); return
        lead, trail = (Qt.AlignRight, Qt.AlignLeft) if rtl else (Qt.AlignLeft, Qt.AlignRight)
        show = self.rows[:n - 1] if len(self.rows) > n else self.rows
        for k, (text, right, tint) in enumerate(show):
            y = r.top() + k * rh; p.setFont(_font(11.5, False)); rw = min(r.width() * .4, p.fontMetrics().horizontalAdvance(str(right)) + 6)
            tr = QRectF(r.left() + rw + 8, y, r.width() - rw - 8, rh) if rtl else QRectF(r.left(), y, r.width() - rw - 8, rh)
            rr = QRectF(r.left(), y, rw, rh) if rtl else QRectF(r.right() - rw, y, rw, rh)
            p.setPen(QColor(tint) if tint else mute); p.drawText(rr, int(trail | Qt.AlignVCenter), str(right))
            p.setFont(_font(12.5, True)); p.setPen(ink)
            p.drawText(tr, int(lead | Qt.AlignVCenter), p.fontMetrics().elidedText(str(text), Qt.ElideRight, int(tr.width())))
            p.setPen(QPen(line, 1)); p.drawLine(QPointF(r.left(), y + rh - .5), QPointF(r.right(), y + rh - .5))
        if len(self.rows) > n:
            p.setFont(_font(11, False)); p.setPen(mute); p.drawText(QRectF(r.left(), r.top() + (n - 1) * rh, r.width(), rh), Qt.AlignCenter, "+%d" % (len(self.rows) - len(show)))
        p.end()


class GalleryCard(Card):
    """أداة من المعرض على الرئيسية أو اللوحة. spec: {"id", "wkey", "title"?, "color"?}. host: النافذة الرئيسية
    (repo، can_sec، صلاحية الاعتماد) — التحميل بخيط خلفي حسب مدة تحديث الأداة، والمخفية لا تُحمَّل."""
    approve = Signal(int)

    def __init__(self, spec, host=None):
        self.spec = dict(spec); self.host = host; m = homewidgets.meta(self.spec.get("wkey")) or homewidgets.meta("clock")
        self.meta = m; self.kind = m["kind"]; self._at = 0.0; self._busy = False; self._feed = None
        super().__init__(self.spec.get("title") or m["title"], m["icon"])
        self.setMinimumHeight(110); self.setMinimumWidth(150); self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.color = self.spec.get("color") or "#C99A2E"
        k = self.kind
        if k in ("num", "clock"):
            self.big = QLabel("…"); self.big.setObjectName("cardbig"); self.big.setStyleSheet("font-size:30px")
            self.unit = QLabel(""); self.unit.setObjectName("cardmuted"); self.unit.setStyleSheet("font-size:13px;font-weight:800")
            hb = QHBoxLayout(); hb.setSpacing(6); hb.addWidget(self.big); hb.addWidget(self.unit, 0, Qt.AlignBottom); hb.addStretch(); self.body.addLayout(hb)
            self.line = ElideLabel(""); self.line.setObjectName("cardmuted"); self.body.addWidget(self.line)
            self.delta = ElideLabel(""); self.delta.setStyleSheet("font-size:12px;font-weight:800"); self.body.addWidget(self.delta); self.body.addStretch()
            self.setMinimumHeight(80); self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Ignored)   # بصف البطاقات: ما بتطوّل الصف
            if k == "clock":
                self.tick = QTimer(self); self.tick.timeout.connect(self._clock); self.tick.start(1000); self._clock()
        elif k in ("list", "approve"):
            self.rows = _RowsView(); self.body.addWidget(self.rows, 1)
            if k == "approve":
                self.btns = QVBoxLayout(); self.btns.setSpacing(4); self.body.addLayout(self.btns)
        elif k in ("bars", "lib"):
            self.view = VizView(); self.body.addWidget(self.view, 1)
        elif k == "notes":
            self.note = QPlainTextEdit(); self.note.setPlaceholderText(T("اكتب ملاحظتك هنا…")); self.note.setObjectName("cardnote")
            self.note.setStyleSheet("QPlainTextEdit#cardnote{background:transparent;border:none;font-size:13px;color:%s}" % ("#E6EAF7" if _dark() else "#26314F"))
            self.body.addWidget(self.note, 1); self._save_t = QTimer(self); self._save_t.setSingleShot(True); self._save_t.timeout.connect(self._save_note)
            self.note.setPlainText(self._note_get()); self.note.textChanged.connect(lambda: self._save_t.start(1200))
        cs = getattr(host, "can_sec", None)                                 # مراجعة أمنية: أداة من قسم ممنوع عنه ما بتنحمّل
        self.denied = callable(cs) and not homewidgets.permitted(self.spec.get("wkey"), cs)
        if self.denied:
            self._deny()

    def _deny(self):
        msg = "ليس لديك صلاحية لهذه الأداة."
        if self.kind in ("num", "clock"):
            if self.kind == "clock":
                self.tick.stop()
            self.big.setText("—"); self.unit.setText(""); self.line.setText(T(msg))
        elif self.kind in ("list", "approve"):
            self.rows.set_rows([], msg)
        elif self.kind in ("bars", "lib"):
            lb = QLabel(T(msg)); lb.setObjectName("cardmuted"); lb.setWordWrap(True); self.body.insertWidget(0, lb)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if self.kind in ("num", "clock"):                                   # مكان ضيّق: يختفي سطر المقارنة ثم السطر الفرعي
            h = self.height(); self.delta.setVisible(h >= 150 and bool(self.delta.text())); self.line.setVisible(h >= 112)

    # ---- البيانات
    def _note_key(self):
        uid = int(((getattr(self.host, "user", None) or {}).get("id")) or 0)
        return "ui_note_%d_%s" % (uid, str(self.spec.get("id") or "n"))

    def _note_get(self):
        repo = getattr(self.host, "repo", None)
        try:
            return repo.setting(self._note_key(), "") if repo is not None else ""
        except Exception:
            return ""

    def _save_note(self):
        repo = getattr(self.host, "repo", None)
        if repo is not None:
            try:
                repo.set_setting(self._note_key(), self.note.toPlainText()[:2000])
            except Exception:
                pass

    def _clock(self):
        from datetime import datetime
        if not self.isVisible() and self._at:
            return
        n = datetime.now(); self._at = 1.0
        self.big.setText(n.strftime("%H:%M")); self.unit.setText(n.strftime(":%S")); self.line.setText(n.strftime("%Y-%m-%d"))

    def feed(self, items, feed, force=False):
        """من تغذية الرئيسية: بطاقات الدوام تُحسب فوراً، والباقي يُعاد تحميله إذا صار قديماً."""
        self._feed = (items, feed)
        if getattr(self, "denied", False):
            return
        if self.kind == "lib":
            spec = homecustom.clean(homewidgets.lib_spec(self.spec["wkey"]) or {})
            self.view.set(spec["viz"], self.spec.get("color") or spec["color"], homecustom.compute(spec, items, feed)); self._at = time.time()
            return
        self.refresh(force)

    def showEvent(self, e):
        super().showEvent(e)
        if self.kind == "lib" and self._feed is None:
            data = getattr(getattr(self.host, "homebody", None), "_data", None)
            if data:
                self.feed(data[1], data[0])
        elif self.kind in ("num", "list", "bars", "approve"):
            QTimer.singleShot(0, self.refresh)

    def refresh(self, force=False):
        if self.kind not in ("num", "list", "bars", "approve") or self._busy or self.host is None or not self.isVisible() or getattr(self, "denied", False):
            return
        if not force and time.time() - self._at < homewidgets.ttl(self.spec["wkey"]):
            return
        from . import pages
        from .. import fieldperms
        repo = self.host.repo; key = self.spec["wkey"]
        # 100.41.0: لوحة منشورة لدور (أو تخطيط افتراضي) ممكن تحمل أداة مالية لمستخدم ما إله صلاحيتها — ما بتتحمّل أصلاً
        lv = fieldperms.of(repo); can_sec = getattr(self.host, "can_sec", None)
        if not homewidgets.allowed(key, can_sec if callable(can_sec) else (lambda s: True), lv):
            self._at = time.time(); self.show_data({"hidden": True}); return
        self._busy = True

        def done(res, err):
            self._busy = False; self._at = time.time()
            try:
                self.show_data(res if not err else None, err)
            except RuntimeError:                                  # البطاقة انحذفت أثناء التحميل
                pass
        pages.run_bg(self.host, lambda: homewidgets.load(repo, key, lv=lv), done)

    def show_data(self, d, err=None):
        k = self.kind
        if err is not None or d is None:
            if k in ("num",):
                self.big.setText("—"); self.line.setText(T("تعذّر التحميل"))
            elif k in ("list", "approve"):
                self.rows.set_rows([], "تعذّر التحميل")
            return
        if d.get("hidden"):                                         # 100.41.0: ما إله صلاحية القسم أو الحقل مخفي عنه
            msg = "لا تملك صلاحية رؤية هذه الأرقام"
            if k == "num":
                self.big.setText("—"); self.unit.setText(""); self.line.setText(T(msg)); self.delta.setText(""); self.delta.hide()
            elif k in ("list", "approve"):
                self.rows.set_rows([], msg)
            elif k == "bars":
                self.view.set("list", self.color, {"value": 0, "total": 0, "rows": [(T(msg), 1)], "alert": False})
            return
        if k == "num":
            col = "#E5484D" if d.get("alert") else theme.fit(self.color, "#16213F" if _dark() else "#FFFFFF", 3.0)
            self.big.setText(T(str(d.get("value", "0"))) if d.get("text") else str(d.get("value", "0")))
            self.big.setStyleSheet("font-size:%dpx;color:%s" % (22 if d.get("text") else 30, col))
            self.unit.setText(T(d.get("unit") or "")); self.line.setText(T(d.get("sub") or "") if not any(ch.isdigit() for ch in str(d.get("sub") or "")) else _tr_num(d.get("sub")))
            dl = d.get("delta")
            if dl is None:
                self.delta.setText(""); self.delta.hide()
            else:
                up = dl >= 0; self.delta.setVisible(self.height() >= 150); self.delta.setText(("▲ " if up else "▼ ") + "%.1f%% " % abs(dl) + T(d.get("delta_note") or ""))
                self.delta.setStyleSheet("font-size:12px;font-weight:800;color:%s" % ("#16A34A" if up else "#E5484D"))
        elif k == "list":
            self.rows.set_rows([(T(a) if not any(ch.isdigit() for ch in str(a)) else _tr_num(a), T(str(b)) if not any(ch.isdigit() for ch in str(b)) else _tr_num(b), c)
                                for a, b, c in d.get("rows") or []])
        elif k == "bars" and d.get("masked"):                       # مقنّع: أسماء الأقسام بلا مبالغ
            self.view.set("list", self.color, {"value": 0, "total": 0, "rows": [(T(a), 1) for a, _b in d.get("bars") or []], "alert": False})
        elif k == "bars":
            self.view.set("hbars", self.color, {"value": 0, "total": 0, "rows": [(T(a), b) for a, b in d.get("bars") or []], "alert": False})
        elif k == "approve":
            while self.btns.count():
                it = self.btns.takeAt(0); w = it.widget()
                if w is not None:
                    w.setParent(None); w.deleteLater()
            items = d.get("items") or []
            if d.get("off") and not items:
                return self.rows.set_rows([], "اعتماد الإضافي غير مفعّل: يُحتسب الإضافي تلقائياً")
            can = bool(getattr(self.host, "can_approve", lambda s: False)("overtime"))
            if not can:
                return self.rows.set_rows([(it["text"], it["right"], "#F59E0B") for it in items], "لا طلبات إضافي بانتظارك ✓")
            self.rows.set_rows([], "لا طلبات إضافي بانتظارك ✓"); self.rows.setVisible(not items)
            for it in items[:max(1, (self.height() - 70) // 34)]:
                f = QFrame(); f.setObjectName("minirow"); h = QHBoxLayout(f); h.setContentsMargins(9, 3, 6, 3); h.setSpacing(6)
                a = ElideLabel(_tr_num(it["text"])); a.setObjectName("cardrow"); b = QLabel(_tr_num(it["right"])); b.setObjectName("cardmuted")
                ok = QPushButton(T("اعتماد")); ok.setObjectName("cardbtn"); ok.setCursor(Qt.PointingHandCursor)
                bg, fg = theme.solid("#10B981"); ok.setStyleSheet("background:%s;color:%s;padding:3px 10px" % (bg, fg))
                ok.clicked.connect(lambda _=False, rid=it["id"]: self.approve.emit(int(rid)))
                h.addWidget(a, 1); h.addWidget(b); h.addWidget(ok); self.btns.addWidget(f)


def _tr_num(s):
    """نص فيه أرقام متغيّرة: الترجمة الآلية (tr) نفسها اللي بتستعملها باقي الشاشات."""
    from .. import i18n
    s = str(s or "")
    if i18n.get_lang() != "en":
        return s
    import re
    nums = re.findall(r"\d[\d\-:/.]*", s)
    if nums and i18n._AR.search(s):                         # «موعد الصرف 2026-12-28»: الرقم/التاريخ مكان %s بالقاموس (قبل الترجمة كلمة بكلمة)
        pat = re.sub(r"\d[\d\-:/.]*", "%s", s); t = i18n.T(pat)
        if t != pat and t.count("%s") == len(nums):
            return t % tuple(nums)
    try:
        out = i18n.tr(s)
    except Exception:
        return s
    return out


# ======================================================================= اللوحة الحرّة
class BoardView(QWidget):
    """لوحة حرّة: صف أيقونات بالأعلى، وتحته شبكة 12 عموداً — كل أداة بمكانها (x, y) ومقاسها (w, h) بالخانات."""
    shortcut = Signal(dict)
    GAP = 14

    def __init__(self, host, board):
        super().__init__(); self.host = host; self.board = board; self.cards = {}; self._unit = (100.0, 90.0)
        self.bar = ShortcutBar(); self.bar.setParent(self); self.bar.activated.connect(self.shortcut.emit)
        self.rebuild()

    def rebuild(self, board=None):
        if board is not None:
            self.board = board
        want = {w["id"]: w for w in self.board.get("widgets", [])}
        for wid in [k for k, c in self.cards.items() if k not in want or c.spec.get("wkey") != want[k]["key"] or c.spec.get("title") != want[k]["opts"].get("title")]:
            c = self.cards.pop(wid); c.setParent(None); c.deleteLater()
        for wid, w in want.items():
            if wid not in self.cards:
                spec = {"id": wid, "wkey": w["key"], "title": w["opts"].get("title"), "color": w["opts"].get("color")}
                c = GalleryCard(spec, self.host); c.setParent(self); c.approve.connect(lambda rid: getattr(self.host, "approve_ot", lambda r: None)(rid))
                self.cards[wid] = c; c.show()
                data = getattr(getattr(self.host, "homebody", None), "_data", None)
                if data and c.kind == "lib":
                    c.feed(data[1], data[0])
        self.bar.set_items(self.board.get("shortcuts", []))
        self._place()

    def set_editing(self, on):
        self.bar.set_items(self.board.get("shortcuts", []), on); self._place()

    def unit(self):
        return self._unit

    def top(self):
        return (self.bar.height() + self.GAP) if not self.bar.isHidden() else 0

    def _place(self):
        W = max(300, self.width()); g = self.GAP
        par = self.parentWidget(); H = par.height() if par is not None else self.height()
        cw = (W - g * (homeboards.COLS - 1)) / float(homeboards.COLS)
        self.bar.setGeometry(0, 0, W, self.bar.height()); top = self.top()
        rh = max(72.0, (H - top - g * (homeboards.ROWS - 1)) / float(homeboards.ROWS)); self._unit = (cw, rh)
        for wid, c in self.cards.items():
            w = next((x for x in self.board.get("widgets", []) if x["id"] == wid), None)
            if w is None:
                continue
            c.setGeometry(self.cell_rect(w))
        need = top + int(homeboards.rows_used(self.board) * (rh + g))
        self.setMinimumHeight(need)

    def cell_rect(self, w):
        cw, rh = self._unit; g = self.GAP; top = self.top()
        x = w["x"] * (cw + g); width = w["w"] * cw + (w["w"] - 1) * g
        if self.layoutDirection() == Qt.RightToLeft:
            x = self.width() - x - width
        return QRect(int(x), int(top + w["y"] * (rh + g)), int(width), int(w["h"] * rh + (w["h"] - 1) * g))

    def cell_at(self, pos, w=1):
        """الخانة تحت نقطة محلية (للإفلات)."""
        cw, rh = self._unit; g = self.GAP; x = pos.x()
        if self.layoutDirection() == Qt.RightToLeft:
            x = self.width() - x
        cx = int(x // (cw + g)); cy = int(max(0, pos.y() - self.top()) // (rh + g))
        return max(0, min(homeboards.COLS - w, cx)), max(0, cy)

    def resizeEvent(self, e):
        super().resizeEvent(e); self._place()

    def feed(self, items, feed, counts):
        for c in self.cards.values():
            if c.isVisible():
                c.feed(items, feed)
        self.bar.set_counts(counts)


# ======================================================================= صمّم أيقونة اختصار
def _qss():
    dk = _dark(); bg, ink, line, soft = ("#0F172A", "#F1F5F9", "#334155", "#1E293B") if dk else ("#FFFFFF", "#141B3A", "#E6DCC3", "#F6F1E3")
    return ("QDialog{background:%(bg)s}QDialog QLabel{background:transparent;color:%(ink)s}"
            "QLabel#sch{font-size:14px;font-weight:900}QLabel#schint{color:%(hint)s;font-size:12px;font-weight:600}"
            "QPushButton#scopt{background:%(soft)s;color:%(ink)s;border:1.5px solid transparent;border-radius:11px;padding:6px 14px;font-weight:800;font-size:13px}"
            "QPushButton#scopt:checked{background:#141B3A;color:#F3D98B}"
            "QPushButton#scic{background:%(soft)s;border:2px solid transparent;border-radius:12px}QPushButton#scic:checked{border:2px solid %(ink)s}"
            "QPushButton#scgold{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none;border-radius:12px;padding:9px 20px;font-weight:900;font-size:14px}"
            "QPushButton#scbtn{background:%(bg)s;color:%(ink)s;border:1.5px solid %(line)s;border-radius:12px;padding:8px 16px;font-weight:800}"
            "QFrame#scprev{background:%(soft)s;border-radius:18px}QFrame#scdark{background:#0B1430;border-radius:16px}QFrame#sclight{background:#FBF7EC;border:1px solid #E6DCC3;border-radius:16px}") % {"bg": bg, "ink": ink, "line": line, "soft": soft, "hint": "#B4BDCC" if dk else "#475569"}


class ShortcutDialog(QDialog):
    """نافذة «صمّم أيقونة اختصار»: الاسم، ما تفعله، الأيقونة، اللون والشكل، الحجم، رقم صغير، اختصار كيبورد، ومجلد —
    مع معاينة حيّة بالوضعين الفاتح والليلي."""
    def __init__(self, parent, actions, spec=None, folders=()):
        super().__init__(parent); self.setWindowTitle(T("صمّم أيقونة اختصار")); self.setStyleSheet(_qss()); self.setMinimumSize(860, 600)
        self.actions = list(actions); self.spec = homeboards.clean_shortcut(spec or {"action": self.actions[0][0] if self.actions else "", "name": T(self.actions[0][1]) if self.actions else ""})
        self._named = bool(spec)
        root = QHBoxLayout(self); root.setContentsMargins(20, 18, 20, 16); root.setSpacing(18)
        form = QVBoxLayout(); form.setSpacing(10); root.addLayout(form, 3)
        hd = QLabel(T("صمّم أيقونة اختصار")); hd.setStyleSheet("font-size:20px;font-weight:900"); form.addWidget(hd)
        g = QGridLayout(); g.setHorizontalSpacing(14); g.setVerticalSpacing(10); form.addLayout(g); row = 0

        def head(text, hint=""):
            w = QWidget(); v = QVBoxLayout(w); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
            a = QLabel(T(text)); a.setObjectName("sch"); v.addWidget(a)
            if hint:
                b = QLabel(T(hint)); b.setObjectName("schint"); v.addWidget(b)
            return w
        self.name = QLineEdit(self.spec["name"]); self.name.setMaxLength(30); self.name.textEdited.connect(self._name_edit)
        g.addWidget(head("الاسم", "النص الظاهر تحت الأيقونة"), row, 0); g.addWidget(self.name, row, 1); row += 1
        self.act = QComboBox()
        for key, title, _ic in self.actions:
            self.act.addItem(T(title), key)
        self.act.setCurrentIndex(max(0, self.act.findData(self.spec["action"]))); self.act.activated.connect(self._act)
        g.addWidget(head("ما يحدث عند الضغط عليها", "تفتح صفحة، أو تقرير، أو تعمل عملية مباشرة"), row, 0); g.addWidget(self.act, row, 1); row += 1
        form.addWidget(head("الأيقونة"))
        ig = QGridLayout(); ig.setSpacing(6); grp = QButtonGroup(self); self.icon_btns = {}
        for n, ic in enumerate(homeboards.ICON_CHOICES):
            b = QPushButton(); b.setObjectName("scic"); b.setCheckable(True); b.setFixedSize(40, 40); b.setCursor(Qt.PointingHandCursor)
            from PySide6.QtGui import QIcon
            b.setIcon(QIcon(design2.pix(ic, 22, "#F1F5F9" if _dark() else NAVY, 1.9))); b.setIconSize(QSize(22, 22)); b.setToolTip(ic)
            b.setChecked(ic == self.spec["icon"]); b.clicked.connect(lambda _=False, x=ic: self._put("icon", x)); grp.addButton(b); ig.addWidget(b, n // 16, n % 16)
            self.icon_btns[ic] = b
        form.addLayout(ig)
        form.addWidget(head("اللون والشكل"))
        cl = QHBoxLayout(); cl.setSpacing(8); grp2 = QButtonGroup(self)
        for c in homeboards.COLORS:
            b = QPushButton(); b.setCheckable(True); b.setFixedSize(32, 32); b.setCursor(Qt.PointingHandCursor); b.setChecked(c == self.spec["color"])
            b.setStyleSheet("QPushButton{background:%s;border-radius:16px;border:3px solid transparent}QPushButton:checked{border:3px solid %s}" % (c, "#F3D98B" if _dark() else NAVY))
            b.clicked.connect(lambda _=False, x=c: self._put("color", x)); grp2.addButton(b); cl.addWidget(b)
        cl.addSpacing(14)
        self._opts(cl, homeboards.SHAPES, "shape"); cl.addStretch(); form.addLayout(cl)
        sl = QHBoxLayout(); sl.addWidget(head("الحجم")); self._opts(sl, homeboards.SC_SIZES, "size"); sl.addStretch(); form.addLayout(sl)
        g2 = QGridLayout(); g2.setHorizontalSpacing(14); g2.setVerticalSpacing(8); form.addLayout(g2)
        self.badge = QComboBox()
        for k, t in homeboards.BADGES:
            self.badge.addItem(T(t), k)
        self.badge.setCurrentIndex(max(0, self.badge.findData(self.spec["badge"]))); self.badge.activated.connect(lambda _i: self._put("badge", self.badge.currentData()))
        g2.addWidget(head("رقم صغير فوق الأيقونة", "مثلاً عدد الطلبات المعلّقة"), 0, 0); g2.addWidget(self.badge, 0, 1)
        self.key = QComboBox()
        for k in homeboards.KEYS:
            self.key.addItem(k or T("بدون"), k)
        self.key.setCurrentIndex(max(0, self.key.findData(self.spec["key"]))); self.key.activated.connect(lambda _i: self._put("key", self.key.currentData()))
        g2.addWidget(head("اختصار كيبورد"), 1, 0); g2.addWidget(self.key, 1, 1)
        self.folder = QComboBox(); self.folder.setEditable(True); self.folder.addItem(T("بدون مجلد"), "")
        for f in folders:
            self.folder.addItem(f, f)
        i = self.folder.findData(self.spec["folder"]); self.folder.setCurrentIndex(max(0, i))
        if i < 0 and self.spec["folder"]:
            self.folder.setEditText(self.spec["folder"])
        self.folder.lineEdit().setPlaceholderText(T("اسم مجلد جديد…"))
        g2.addWidget(head("مجلد", "تجمع أكثر من أيقونة بمجلد واحد"), 2, 0); g2.addWidget(self.folder, 2, 1)
        form.addStretch()
        bl = QHBoxLayout(); ok = QPushButton(T("إضافة للشاشة") if not spec else T("حفظ الأيقونة")); ok.setObjectName("scgold"); ok.clicked.connect(self._ok)
        cn = QPushButton(T("إلغاء")); cn.setObjectName("scbtn"); cn.clicked.connect(self.reject)
        self.rm = QPushButton(T("حذف الأيقونة")); self.rm.setObjectName("scbtn"); self.rm.setVisible(bool(spec)); self.rm.clicked.connect(self._remove)
        bl.addWidget(ok); bl.addWidget(cn); bl.addStretch(); bl.addWidget(self.rm); form.addLayout(bl)
        # المعاينة
        pv = QFrame(); pv.setObjectName("scprev"); pl = QVBoxLayout(pv); pl.setContentsMargins(18, 16, 18, 16); pl.setSpacing(10)
        a = QLabel(T("معاينة")); a.setObjectName("sch"); a.setAlignment(Qt.AlignCenter); pl.addWidget(a)
        b1 = QLabel(T("بالوضع النهاري:")); b1.setObjectName("schint"); b1.setAlignment(Qt.AlignCenter); pl.addWidget(b1)
        lf = QFrame(); lf.setObjectName("sclight"); lf.setProperty("royal_fixed", True)          # معاينة النهاري بتضل فاتحة حتى بالوضع الليلي
        lf.setStyleSheet("QFrame#sclight{background:#FBF7EC;border:1px solid #E6DCC3;border-radius:16px}"); ll = QVBoxLayout(lf); ll.setContentsMargins(16, 12, 16, 12); self.pv_light = _PreviewHost(False); ll.addWidget(self.pv_light, 0, Qt.AlignHCenter)
        pl.addWidget(lf, 0, Qt.AlignHCenter)
        b2 = QLabel(T("بالوضع الليلي:")); b2.setObjectName("schint"); b2.setAlignment(Qt.AlignCenter); pl.addWidget(b2)
        dk = QFrame(); dk.setObjectName("scdark"); dl = QVBoxLayout(dk); dl.setContentsMargins(16, 12, 16, 12); self.pv_dark = _PreviewHost(True); dl.addWidget(self.pv_dark, 0, Qt.AlignHCenter)
        pl.addWidget(dk, 0, Qt.AlignHCenter)
        h3 = QLabel(T("يمكنك جمع أكثر من أيقونة في مجلد واحد بسحب بعضها فوق بعض في وضع التعديل")); h3.setObjectName("schint"); h3.setWordWrap(True); h3.setAlignment(Qt.AlignCenter)
        pl.addWidget(h3); pl.addStretch(); root.addWidget(pv, 2)
        self.removed = False; self._preview()
        # 100.41.0 فحص الواجهة: الارتفاع على قد المحتوى (بـ600 كانت آخر 3 قوائم تنعصر وتنقص نصوصها) وضمن شاشة 1366×768
        from PySide6.QtWidgets import QApplication
        scr = (parent.screen() if parent is not None else None) or QApplication.primaryScreen()
        hmax = scr.availableGeometry().height() - 40 if scr is not None else 720
        need = min(max(600, root.sizeHint().height()), hmax); self.setMinimumSize(860, need); self.resize(max(860, self.width()), need)

    def _opts(self, lay, options, field):
        grp = QButtonGroup(self)
        for k, t in options:
            b = QPushButton(T(t)); b.setObjectName("scopt"); b.setCheckable(True); b.setChecked(self.spec[field] == k); b.setCursor(Qt.PointingHandCursor)
            b.setMinimumWidth(b.sizeHint().width())          # 100.41.0: ما ينضغط النص («Rounded square» كان ينقص)
            b.clicked.connect(lambda _=False, x=k: self._put(field, x)); grp.addButton(b); lay.addWidget(b)

    def _name_edit(self, _t):
        self._named = True; self._put("name", self.name.text())

    def _act(self, _i):
        key = self.act.currentData(); self.spec["action"] = key
        hit = next((a for a in self.actions if a[0] == key), None)
        if hit and not self._named:
            self.name.setText(T(hit[1])); self.spec["name"] = T(hit[1])
            if hit[2] in homeboards.ICON_CHOICES:
                self.spec["icon"] = hit[2]; self.icon_btns[hit[2]].setChecked(True)
        self._preview()

    def _put(self, field, val):
        self.spec[field] = val; self._preview()

    def _preview(self):
        s = homeboards.clean_shortcut(dict(self.spec, name=self.name.text() or self.spec.get("name")))
        self.pv_light.set(s); self.pv_dark.set(s)

    def result_spec(self):
        f = self.folder.currentText().strip()
        f = "" if f == T("بدون مجلد") else f
        return homeboards.clean_shortcut(dict(self.spec, name=self.name.text().strip() or self.spec.get("name"), folder=f))

    def _ok(self):
        if not self.spec.get("action"):
            return
        self.accept()

    def _remove(self):
        self.removed = True; self.accept()


class _PreviewHost(QWidget):
    def __init__(self, dark):
        super().__init__(); self.dark = dark; self.h = QHBoxLayout(self); self.h.setContentsMargins(0, 0, 0, 0); self.tile = None

    def set(self, spec):
        if self.tile is not None:
            self.tile.setParent(None); self.tile.deleteLater()
        self.tile = ShortcutTile(spec, 3 if spec.get("badge") else 0, dark=self.dark); self.tile.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.h.addWidget(self.tile); sz = self.tile.sizeHint(); self.setFixedSize(max(sz.width(), 140 if spec.get("shape") == "wide" else sz.width()) + 4, sz.height() + 4)
