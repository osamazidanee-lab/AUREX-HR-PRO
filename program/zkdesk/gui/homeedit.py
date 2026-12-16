"""100.41.0 — «وضع تعديل الشاشة» على الرئيسية نفسها (التصميم المعتمد 09/10): شريط علوي فيه حفظ / إلغاء / رجوع للشكل
الأصلي، كل مربع بإطار منقّط وأدواته (سحب للنقل، زاوية للتكبير، ترس للإعدادات، × للإخفاء)، ومعرض أدوات جانبي بالبحث
والتصنيفات. التعديل مباشر على الشاشة وما بيتثبّت إلا بـ«حفظ» — «إلغاء» يرجّع كل شيء كما كان.
الرئيسية تبقى بنفس شكلها المعتمد بالضبط إذا ما تغيّر شيء: الإطارات والأدوات بطبقة فوقها بس."""
import copy

from PySide6.QtCore import QEvent, QMimeData, QObject, QPoint, QRect, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QDrag, QPainter, QPen
from PySide6.QtWidgets import (QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel, QLineEdit, QMenu, QPushButton, QScrollArea,
                               QSizePolicy, QVBoxLayout, QWidget)

from .. import homeboards, homecustom, homewidgets, perms, uiprefs
from ..i18n import T
from . import design2, pages, theme
from .homeboard import NAVY, ShortcutDialog, ShortcutTile, _font

MIME = "application/x-aurex-widget"
BLUE = "#3B82F6"
SIZE_NAMES = {"S": "صغير", "M": "وسط", "L": "كبير", "XL": "أكبر"}


def _dark():
    return bool(getattr(theme, "DARK", False))


# ======================================================================= أدوات المربع (× ترس زاوية)
class ToolDot(QPushButton):
    """زر دائري صغير بأيقونة خطية (× أحمر أو ترس أبيض) فوق إطار المربع."""
    def __init__(self, parent, icon, red=False, tip=""):
        super().__init__(parent); self.setFixedSize(24, 24); self.setCursor(Qt.PointingHandCursor); self.setToolTip(T(tip))
        self.red, self.icon_name = red, icon; self.setFocusPolicy(Qt.NoFocus)

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        p.setPen(QPen(QColor("#FFFFFF"), 1.5)); p.setBrush(QColor("#E5484D" if self.red else ("#1E293B" if _dark() else "#FFFFFF")))
        p.drawEllipse(r)
        pm = design2.pix(self.icon_name, 13, "#FFFFFF" if (self.red or _dark()) else NAVY, 2.4)
        p.drawPixmap(QRectF(r.center().x() - 6.5, r.center().y() - 6.5, 13, 13), pm, QRectF(pm.rect())); p.end()


class Grip(QWidget):
    """زاوية التكبير/التصغير (أسفل المربع من طرفه)."""
    def __init__(self, parent, layer, key):
        super().__init__(parent); self.layer, self.key = layer, key; self.setFixedSize(22, 22); self.setToolTip(T("اسحب لتكبير أو تصغير المربع"))
        self.setCursor(Qt.SizeFDiagCursor if parent.layoutDirection() == Qt.RightToLeft else Qt.SizeBDiagCursor); self._at = None

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setPen(QPen(QColor(BLUE), 3.2, Qt.SolidLine, Qt.RoundCap))
        rtl = self.layoutDirection() == Qt.RightToLeft; x = 4 if rtl else self.width() - 4; y = self.height() - 4
        p.drawLine(x, y, x, y - 12); p.drawLine(x, y, x + (12 if rtl else -12), y); p.end()

    def mousePressEvent(self, e):
        self._at = e.globalPosition().toPoint(); self.layer.editor.resize_begin(self.key)

    def mouseMoveEvent(self, e):
        if self._at is not None:
            d = e.globalPosition().toPoint() - self._at; self.layer.editor.resize_step(self.key, d.x(), d.y())

    def mouseReleaseEvent(self, e):
        if self._at is not None:
            d = e.globalPosition().toPoint() - self._at; self._at = None; self.layer.editor.resize_end(self.key, d.x(), d.y())


class EditLayer(QWidget):
    """طبقة شفافة فوق الرئيسية/اللوحة أثناء التعديل: ترسم الإطارات المنقّطة، وتلتقط الفأرة (فما بتنكبس أزرار البطاقات)،
    وتستقبل إفلات أدوات المعرض."""
    def __init__(self, host, editor):
        super().__init__(host); self.host, self.editor = host, editor; self.setAcceptDrops(True); self.setMouseTracking(True)
        self._press = None; self._drag = False; self._ghost = None; self._target = None; self._tools = []
        host.installEventFilter(self); self.setGeometry(host.rect()); self.show(); self.raise_()

    def eventFilter(self, obj, e):
        if obj is self.host and e.type() in (QEvent.Resize, QEvent.LayoutRequest):
            QTimer.singleShot(0, self.sync)
        return False

    def rect_of(self, b):
        w = b["w"]
        return QRect(w.mapTo(self.host, QPoint(0, 0)), w.size())

    def blocks(self):
        return [b for b in self.editor.blocks(self.host) if b["w"].isVisible()]

    def sync(self):
        try:
            self.setGeometry(self.host.rect()); self.raise_()
        except RuntimeError:
            return
        for t in self._tools:
            t.setParent(None); t.deleteLater()
        self._tools = []; rtl = self.layoutDirection() == Qt.RightToLeft
        for b in self.blocks():
            r = self.rect_of(b); caps = b.get("caps", ())
            x0 = r.left() + 8 if rtl else r.right() - 8 - 24          # الأدوات بطرف المربع (يسار بالعربي)
            step = 28 if rtl else -28
            if "hide" in caps:
                t = ToolDot(self, "x", True, "إخفاء"); t.move(x0, r.top() - 10); t.clicked.connect(lambda _=False, k=b["key"]: self.editor.hide(k)); t.show(); self._tools.append(t)
                x0 += step
            if "gear" in caps:
                t = ToolDot(self, "settings", False, "إعدادات"); t.move(x0, r.top() - 10)
                t.clicked.connect(lambda _=False, k=b["key"], w=t: self.editor.gear(k, w.mapToGlobal(QPoint(0, w.height())))); t.show(); self._tools.append(t)
            if "resize" in caps:
                g = Grip(self, self, b["key"]); g.move(r.left() + 1 if rtl else r.right() - 22, r.bottom() - 22); g.show(); self._tools.append(g)
        self.update()

    def block_at(self, pos, skip=None):
        for b in self.blocks():
            if b["key"] != skip and self.rect_of(b).contains(pos):
                return b
        return None

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); sel = self.editor.selected
        for b in self.blocks():
            if b.get("frame") is False:
                continue
            r = QRectF(self.rect_of(b)).adjusted(-3, -3, 3, 3)
            on = b["key"] == sel or (self._target is not None and b["key"] == self._target)
            p.setPen(QPen(QColor("#C99A2E" if on else BLUE), 2.4 if on else 1.8, Qt.DashLine)); p.setBrush(QColor(201, 154, 46, 26) if on else Qt.NoBrush)
            p.drawRoundedRect(r, 18, 18)
        if self._ghost is not None:
            p.setPen(QPen(QColor("#C99A2E"), 2, Qt.DashLine)); p.setBrush(QColor(59, 130, 246, 40)); p.drawRoundedRect(QRectF(self._ghost), 18, 18)
        p.end()

    # ---- السحب والنقر
    def mousePressEvent(self, e):
        if e.button() != Qt.LeftButton:
            return
        pos = e.position().toPoint(); b = self.block_at(pos)
        self._press = (b["key"] if b else None, pos, self.rect_of(b) if b else None); self._drag = False

    def mouseMoveEvent(self, e):
        if not self._press or not self._press[0]:
            return
        pos = e.position().toPoint(); key, at, r = self._press
        if not self._drag and (pos - at).manhattanLength() < 7:
            return
        if not self._drag and not self.editor.can_move(key):
            return
        self._drag = True; self._ghost = r.translated(pos - at)
        self._target, cell = self.editor.drop_hint(key, self.mapToGlobal(pos))
        if cell is not None:
            self._ghost = cell
        self.update()

    def mouseReleaseEvent(self, e):
        if not self._press:
            return
        key, at, _r = self._press; pos = e.position().toPoint(); drag = self._drag
        self._press = None; self._drag = False; self._ghost = None; self._target = None; self.update()
        if not key:
            return
        if drag:
            self.editor.drop(key, self.mapToGlobal(pos))
        else:
            self.editor.click(key, self.mapToGlobal(pos))

    def dragEnterEvent(self, e):
        if e.mimeData().hasFormat(MIME):
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        if e.mimeData().hasFormat(MIME):
            e.acceptProposedAction()
            self._target, cell = self.editor.drop_hint(None, self.mapToGlobal(e.position().toPoint())); self._ghost = cell; self.update()

    def dragLeaveEvent(self, e):
        self._target = None; self._ghost = None; self.update()

    def dropEvent(self, e):
        key = bytes(e.mimeData().data(MIME)).decode("utf-8"); gpos = self.mapToGlobal(e.position().toPoint())
        self._target = None; self._ghost = None; self.update(); e.acceptProposedAction()
        QTimer.singleShot(0, lambda: self.editor.add_widget(key, gpos))


# ======================================================================= معرض الأدوات
class GalleryItem(QFrame):
    """أداة بالمعرض: أيقونة، عنوان، وصف، وسم التصنيف، وزر +. تُسحب للشاشة أو تُضاف بالزر."""
    add = Signal(str)

    def __init__(self, m):
        super().__init__(); self.m = m; self.setObjectName("galitem"); self.setCursor(Qt.OpenHandCursor); self._at = None
        h = QHBoxLayout(self); h.setContentsMargins(12, 9, 10, 9); h.setSpacing(10)
        ic = QLabel(); ic.setPixmap(design2.disc(m["icon"], 40, "#B8901F", "#3A2F12" if _dark() else "#FBF3DF", .5)); h.addWidget(ic)
        # 100.41.0 فحص الواجهة: العنوان والوصف كاملين (كانوا يتقصّوا «تكلفة رواتب ...» لأن وسم التصنيف كان بنفس السطر) —
        # الوسم صار تحت الوصف، والنص بيلفّ لسطر ثاني إذا لزم.
        v = QVBoxLayout(); v.setSpacing(2); a = QLabel(T(m["title"])); a.setObjectName("galtitle"); b = QLabel(T(m["desc"])); b.setObjectName("galdesc")
        for lb in (a, b):
            lb.setWordWrap(True); lb.setMinimumWidth(10); lb.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        tag = QLabel(T(homewidgets.CAT_NAME.get(m["cat"], ""))); tag.setObjectName("galtag")
        v.addWidget(a); v.addWidget(b); v.addWidget(tag, 0, Qt.AlignLeading); h.addLayout(v, 1)
        plus = QPushButton(); plus.setObjectName("galplus"); plus.setFixedSize(30, 30); plus.setCursor(Qt.PointingHandCursor); plus.setToolTip(T("إضافة للشاشة"))
        from PySide6.QtGui import QIcon
        plus.setIcon(QIcon(design2.pix("plus", 16, "#B8901F", 2.6))); plus.setIconSize(QSize(16, 16))
        plus.clicked.connect(lambda: self.add.emit(m["key"])); h.addWidget(plus)
        self.setToolTip(T("اسحبها لمكانها على الشاشة، أو اضغط +"))

    def mousePressEvent(self, e):
        self._at = e.position().toPoint()

    def mouseMoveEvent(self, e):
        if self._at is None or (e.position().toPoint() - self._at).manhattanLength() < 8:
            return
        self._at = None; md = QMimeData(); md.setData(MIME, self.m["key"].encode("utf-8"))
        dr = QDrag(self); dr.setMimeData(md); dr.setPixmap(self.grab().scaledToWidth(220, Qt.SmoothTransformation))
        pan = getattr(self, "panel", None)
        if pan is not None:
            pan.hide()                                   # المعرض يختفي أثناء السحب فيبان المكان اللي تحته
        try:
            dr.exec(Qt.CopyAction)
        finally:
            if pan is not None:
                pan.show(); pan.raise_()

    def mouseReleaseEvent(self, e):
        self._at = None


def _gallery_qss():
    dk = _dark(); bg, ink, mute, line, soft = ("#0F172A", "#F1F5F9", "#94A3B8", "#334155", "#1E293B") if dk else ("#FFFFFF", NAVY, "#5F6479", "#E6E8EF", "#F4F5F9")
    return ("QFrame#gallery{background:%(bg)s;border:1.5px solid %(line)s;border-radius:20px}"
            "QFrame#gallery QLabel{background:transparent;color:%(ink)s}QLabel#galhead{font-size:19px;font-weight:900}"
            "QFrame#galitem{background:%(bg)s;border:1.5px solid %(line)s;border-radius:16px}QFrame#galitem:hover{border-color:%(blue)s}"
            "QLabel#galtitle{font-size:14px;font-weight:900}QLabel#galdesc{color:%(mute)s;font-size:11.5px}"
            "QLabel#galtag{background:rgba(16,185,129,.14);color:%(tag)s;border-radius:10px;padding:2px 9px;font-size:11px;font-weight:800}"
            "QPushButton#galplus{background:%(soft)s;border:none;border-radius:15px}QPushButton#galplus:hover{background:#F3D98B}"
            "QPushButton#galchip{background:%(soft)s;color:%(ink)s;border:none;border-radius:13px;padding:5px 12px;font-weight:800;font-size:12.5px}"
            "QPushButton#galchip:checked{background:#141B3A;color:#F3D98B}"
            "QLineEdit#galsearch{border:1.5px solid %(line)s;border-radius:14px;padding:8px 12px;font-size:13px;background:%(bg)s;color:%(ink)s}") % {
        "bg": bg, "ink": ink, "mute": mute, "line": line, "soft": soft, "blue": BLUE, "tag": "#34D399" if dk else "#047857",
        "side": "right" if theme_rtl() else "left"}


def theme_rtl():
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance()
    return app is not None and app.layoutDirection() == Qt.RightToLeft


class GalleryPanel(QFrame):
    """«أضف أداة للشاشة»: بحث + تصنيفات + قائمة الأدوات المسموحة لهذا المستخدم."""
    add = Signal(str)

    def __init__(self, items):
        super().__init__(); self.setObjectName("gallery"); self.setFixedWidth(330); self.setStyleSheet(_gallery_qss()); self.setProperty("royal_fixed", True)
        self.all = list(items); self.cat = ""
        v = QVBoxLayout(self); v.setContentsMargins(16, 14, 14, 10); v.setSpacing(10)
        hd = QHBoxLayout(); ic = QLabel(); ic.setPixmap(design2.pix("plus", 22, "#B8901F", 2.8)); hd.addWidget(ic)
        t = QLabel(T("أضف أداة للشاشة")); t.setObjectName("galhead"); hd.addWidget(t, 1); v.addLayout(hd)
        self.q = QLineEdit(); self.q.setObjectName("galsearch"); self.q.setPlaceholderText(T("ابحث بين %d أداة…") % (len(self.all) + 1)); self.q.setClearButtonEnabled(True)
        self.q.textChanged.connect(self._fill); v.addWidget(self.q)
        g = QGridLayout(); g.setSpacing(6); self.chips = {}
        for n, (k, name) in enumerate(homewidgets.CATS):
            b = QPushButton(T(name)); b.setObjectName("galchip"); b.setCheckable(True); b.setChecked(k == ""); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, x=k: self._cat(x)); g.addWidget(b, n // 3, n % 3); self.chips[k] = b
        v.addLayout(g)
        self.list_host = QWidget(); self.lv = QVBoxLayout(self.list_host); self.lv.setContentsMargins(0, 2, 4, 2); self.lv.setSpacing(8)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setWidget(self.list_host); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        sc.setProperty("no_scrollfx", True)
        sc.setStyleSheet("QScrollArea{background:transparent;border:none}QScrollArea>QWidget>QWidget{background:transparent}"); v.addWidget(sc, 1)
        self._fill()

    def _cat(self, k):
        self.cat = k
        for kk, b in self.chips.items():
            b.setChecked(kk == k)
        self._fill()

    def shown(self):
        return [m for m in homewidgets.search(self.all, self.q.text(), self.cat)]

    def _fill(self, *_):
        while self.lv.count():
            it = self.lv.takeAt(0); w = it.widget()
            if w is not None:
                w.setParent(None); w.deleteLater()
        items = self.shown()
        for m in items:
            gi = GalleryItem(m); gi.panel = self; gi.add.connect(self.add.emit); self.lv.addWidget(gi)
        if not items:
            e = QLabel(T("لا توجد أداة بهذا الاسم")); e.setAlignment(Qt.AlignCenter); e.setStyleSheet("color:#8A8FA3;padding:20px"); self.lv.addWidget(e)
        self.lv.addStretch()


# ======================================================================= الشريط العلوي
class EditBar(QFrame):
    """شريط وضع التعديل فوق رأس البرنامج: الشرح + حفظ / إلغاء / رجوع للشكل الأصلي."""
    def __init__(self, win, editor):
        super().__init__(win); self.setObjectName("editbar"); self.setProperty("royal_fixed", True)
        self.setStyleSheet("QFrame#editbar{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #1D4ED8,stop:1 #2563EB);border:none}"
                           "QFrame#editbar QLabel{color:#FFFFFF;background:transparent;font-size:15px;font-weight:800}"
                           "QPushButton#ebsave{background:#FFFFFF;color:#1D4ED8;border:none;border-radius:14px;padding:8px 22px;font-weight:900;font-size:14px}"
                           "QPushButton#ebbtn{background:transparent;color:#FFFFFF;border:1.5px solid rgba(255,255,255,.75);border-radius:14px;padding:7px 16px;font-weight:800;font-size:14px}"
                           "QPushButton#ebbtn:hover{background:rgba(255,255,255,.14)}QPushButton#ebbtn:checked{background:rgba(11,20,48,.28)}")
        h = QHBoxLayout(self); h.setContentsMargins(18, 8, 18, 8); h.setSpacing(10)
        ic = QLabel(); ic.setPixmap(design2.pix("edit", 20, "#FFFFFF", 2.2)); h.addWidget(ic)
        self.title = QLabel(""); h.addWidget(self.title)
        self.hint = QLabel(T("اسحب أي مربع لمكان جديد، كبّره من الزاوية، الترس لإعداداته، × لإخفائه"))
        self.hint.setStyleSheet("font-size:13px;font-weight:600;color:rgba(255,255,255,.92)"); self.hint.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        h.addWidget(self.hint, 1)
        self.tools = QPushButton(T("الأدوات")); self.tools.setObjectName("ebbtn"); self.tools.setCheckable(True); self.tools.setChecked(True)
        self.tools.setToolTip(T("إظهار/إخفاء معرض الأدوات")); h.addWidget(self.tools); self.tools.clicked.connect(lambda: editor.toggle_gallery())
        self.reset = QPushButton(T("رجوع للشكل الأصلي")); self.reset.setObjectName("ebbtn")
        self.cancel = QPushButton(T("إلغاء")); self.cancel.setObjectName("ebbtn")
        self.save = QPushButton(T("حفظ")); self.save.setObjectName("ebsave")
        from PySide6.QtGui import QIcon
        self.reset.setIcon(QIcon(design2.pix("sync", 16, "#FFFFFF", 2.2))); self.save.setIcon(QIcon(design2.pix("check", 16, "#1D4ED8", 2.8)))
        for b in (self.reset, self.cancel, self.save):
            b.setCursor(Qt.PointingHandCursor); h.addWidget(b)
        self.reset.clicked.connect(editor.reset); self.cancel.clicked.connect(editor.cancel); self.save.clicked.connect(editor.save)


# ======================================================================= منسّق وضع التعديل
class HomeEditor(QObject):
    """يدير جلسة تعديل واحدة للّوحة الظاهرة (الرئيسية أو لوحة حرّة) على نسخ مؤقتة من التخطيط واللوحات."""
    def __init__(self, win):
        super().__init__(win); self.win, self.repo, self.user = win, win.repo, win.user
        self.p0 = copy.deepcopy(uiprefs.load(self.repo, self.user)); self.p = copy.deepcopy(self.p0)
        self.d0 = copy.deepcopy(win.boards); self.d = copy.deepcopy(self.d0); self.bid = self.d.get("active", "home")
        self.selected = ""; self._rz = None
        self.allow = {k: uiprefs.can(self.repo, self.user, k) for k, _t in uiprefs.ALLOW}
        self.bar = EditBar(win, self); self.bar.title.setText(T(homeboards.active(self.d)["name"]) + "  —")
        from .. import fieldperms as FP
        items = homewidgets.available(lambda s: win.can_sec(s) if s else True, FP.of(getattr(win, "repo", None)))     # 100.41.0
        self.gallery = GalleryPanel(items if self.allow["library"] else []); self.gallery.setParent(win); self.gallery.add.connect(lambda k: self.add_widget(k, None))
        self.gallery.setVisible(self.allow["library"]); self.bar.tools.setVisible(self.allow["library"])
        self._set_editing(True)
        self.layer = EditLayer(self.host(), self)
        self.place(); QTimer.singleShot(0, self.layer.sync); QTimer.singleShot(60, self.layer.sync)

    # ---- المكان
    def place(self):
        top = self.win.bar; self.bar.setGeometry(0, 0, self.win.width(), max(56, top.geometry().bottom() + 1)); self.bar.show(); self.bar.raise_()
        # معرض الأدوات: درج عائم بطرف الشاشة (يسار بالعربي) — الرئيسية تبقى بمقاسها وشكلها، والدرج يُطوى بزر «الأدوات»
        nav = self.win.navrow; y = nav.mapTo(self.win, QPoint(0, nav.height())).y() + 10
        foot = self.win.board_tabs.mapTo(self.win, QPoint(0, 0)).y() - 8 if self.win.board_tabs.isVisible() else self.win.height() - 34
        g = self.gallery; x = 14 if self.win.layoutDirection() == Qt.RightToLeft else self.win.width() - g.width() - 14
        g.setGeometry(x, y, g.width(), max(300, foot - y)); g.raise_()

    def toggle_gallery(self):
        self.gallery.setVisible(not self.gallery.isVisible()); self.gallery.raise_(); self.bar.tools.setChecked(self.gallery.isVisible())

    def host(self):
        return self.win.home_inner if self.bid == "home" else self.win.board_view(self.bid)

    def board(self):
        return homeboards.board(self.d, self.bid)

    def _set_editing(self, on):
        if self.bid == "home":
            self.win.homebody.shortcuts.set_items(homeboards.board(self.d, "home")["shortcuts"], on)
            self.win._fit_home()
        else:
            v = self.win.board_view(self.bid); v.board = self.board(); v.set_editing(on)

    # ---- المربعات
    def blocks(self, host):
        out = []
        if self.bid == "home":
            hb = self.win.homebody
            sc = hb.shortcuts
            for t in getattr(sc, "tiles", []):
                if isinstance(t, ShortcutTile):
                    out.append({"key": "sc:" + t.spec["id"], "w": t, "caps": (), "frame": False})
            for key, tile in getattr(self.win, "status_tiles", {}).items():
                out.append({"key": "dock:" + key, "w": tile, "caps": ("hide",) if self.allow["cards"] else ()})
            for key, w in hb.cards.items():
                caps = []
                if self.allow["cards"] and key != "duty":
                    caps.append("hide")
                caps.append("gear")
                if self.allow["sizes"]:
                    caps.append("resize")
                out.append({"key": key, "w": w, "caps": tuple(caps)})
        else:
            v = self.win.board_view(self.bid)
            for t in getattr(v.bar, "tiles", []):
                if isinstance(t, ShortcutTile):
                    out.append({"key": "sc:" + t.spec["id"], "w": t, "caps": (), "frame": False})
            for wid, c in v.cards.items():
                out.append({"key": wid, "w": c, "caps": ("hide", "gear", "resize")})
        return out

    def can_move(self, key):
        if key.startswith("sc:"):
            return self.allow["library"]
        if key.startswith("dock:"):
            return False
        return self.allow["cards"] if self.bid == "home" else True

    def _block(self, key):
        return next((b for b in self.blocks(None) if b["key"] == key), None)

    def live(self):
        """يطبّق النسخة المؤقتة على الشاشة فوراً."""
        if self.bid == "home":
            self.p = uiprefs.normalize(self.p); self.win.apply_ui_prefs(self.p)
            self.win.homebody.shortcuts.set_items(homeboards.board(self.d, "home")["shortcuts"], True)
            self.win._fit_home()
        else:
            v = self.win.board_view(self.bid); v.rebuild(self.board()); v.set_editing(True)
        QTimer.singleShot(0, self.layer.sync)

    # ---- النقر والسحب
    def click(self, key, gpos):
        self.selected = key; self.layer.update()
        if key.startswith("sc:"):
            return self.edit_shortcut(key[3:], gpos)

    def _row_of(self, key):
        return self.win.homebody.row_of(key) if self.bid == "home" else ""

    def drop_hint(self, key, gpos):
        """(مفتاح المربع الهدف، مستطيل الخانة) لإظهار مكان الإفلات أثناء السحب."""
        if self.bid != "home":
            v = self.win.board_view(self.bid); pos = v.mapFromGlobal(gpos)
            w = next((x for x in self.board().get("widgets", []) if x["id"] == key), None)
            ww, hh = (w["w"], w["h"]) if w else (homewidgets.meta(self._drag_key or "clock") or {"size": (3, 2)})["size"]
            x, y = v.cell_at(pos, ww)
            r = v.cell_rect({"x": x, "y": y, "w": ww, "h": hh})
            return None, QRect(v.mapTo(self.layer.host, r.topLeft()), r.size())
        b = self.layer.block_at(self.layer.mapFromGlobal(gpos), key)
        return (b["key"] if b else None), None

    _drag_key = None

    def drop(self, key, gpos):
        if key.startswith("sc:"):
            return self._drop_shortcut(key[3:], gpos)
        if self.bid != "home":
            v = self.win.board_view(self.bid); w = next((x for x in self.board()["widgets"] if x["id"] == key), None)
            if w is None:
                return
            x, y = v.cell_at(v.mapFromGlobal(gpos), w["w"]); homeboards.place_widget(self.board(), key, x, y); return self.live()
        b = self.layer.block_at(self.layer.mapFromGlobal(gpos), key)
        if not b or b["key"].startswith(("dock:", "sc:")):
            return
        tgt = b["key"]; ra, rb = self._row_of(key), self._row_of(tgt)
        if {key, tgt} & {"duty"}:
            other = tgt if key == "duty" else key
            if self._row_of(other) == "side":
                self.p["duty_side"] = "start" if self.p.get("duty_side", "end") == "end" else "end"; return self.live()
            return
        if ra == rb:
            uiprefs.swap(self.p, ra, key, tgt); return self.live()
        spec = next((c for c in self.p["custom"] if c["id"] == key), None)
        if spec is not None and rb in ("strip", "side", "bottom"):
            spec["row"] = rb; self._insert_before(rb, key, tgt); return self.live()
        pages.say(self.win, T("البطاقات الأساسية تتبدّل مع بطاقات نفس صفّها فقط."), True, "تعديل الشاشة")

    def _insert_before(self, row, key, tgt):
        o = [k for k in uiprefs.row_order(self.p, row) if k != key]
        o.insert(o.index(tgt) if tgt in o else len(o), key); self.p.setdefault("order", {})[row] = o

    # ---- التكبير
    def resize_begin(self, key):
        if self.bid == "home":
            st = self._state(key); self._rz = (key, st.get("size", "M"))
        else:
            w = next((x for x in self.board()["widgets"] if x["id"] == key), None)
            self._rz = (key, (w["w"], w["h"]) if w else (3, 2))

    def _grow(self, dx):
        return -dx if self.win.layoutDirection() == Qt.RightToLeft else dx

    def resize_step(self, key, dx, dy, final=False):
        if not self._rz or self._rz[0] != key:
            return
        if self.bid == "home":
            sizes = list(uiprefs.SIZES); i0 = sizes.index(self._rz[1]) if self._rz[1] in sizes else 1
            i = max(0, min(len(sizes) - 1, i0 + int(round(self._grow(dx) / 90.0))))
            if self._state(key).get("size") != sizes[i] or final:
                self._state(key)["size"] = sizes[i]; self.live()
            return
        v = self.win.board_view(self.bid); cw, rh = v.unit(); g = v.GAP; w0, h0 = self._rz[1]
        nw = w0 + int(round(self._grow(dx) / (cw + g))); nh = h0 + int(round(dy / (rh + g)))
        w = next((x for x in self.board()["widgets"] if x["id"] == key), None)
        if w is not None and ((w["w"], w["h"]) != (nw, nh) or final):
            homeboards.resize_widget(self.board(), key, nw, nh); self.live()

    def resize_end(self, key, dx, dy):
        self.resize_step(key, dx, dy, True); self._rz = None

    # ---- الحالة والإعدادات
    def _state(self, key):
        spec = next((c for c in self.p["custom"] if c["id"] == key), None)
        return spec if spec is not None else self.p["cards"].setdefault(key, {"vis": True, "size": "M"})

    def hide(self, key):
        if key.startswith("dock:"):
            self.p.setdefault("dock", {})[key[5:]] = False; return self.live()
        if self.bid != "home":
            homeboards.remove_widget(self.board(), key); return self.live()
        if any(c["id"] == key for c in self.p["custom"]):
            uiprefs.remove_custom(self.p, key)
        else:
            self._state(key)["vis"] = False
        self.live()

    def gear(self, key, gpos):
        m = QMenu(self.win); m.setLayoutDirection(self.win.layoutDirection())
        if self.bid == "home":
            st = self._state(key)
            if self.allow["sizes"]:
                sm = m.addMenu(T("المقاس"))
                for sz in uiprefs.SIZES:
                    a = sm.addAction(T(SIZE_NAMES[sz])); a.setCheckable(True); a.setChecked(st.get("size", "M") == sz)
                    a.triggered.connect(lambda _=False, x=sz: (self._state(key).update(size=x), self.live()))
            if key == "duty":
                vm = m.addMenu(T("طريقة العرض"))
                for vk, vt in (("dept", "حسب الأقسام"), ("all", "كل الموظفين")):
                    a = vm.addAction(T(vt)); a.setCheckable(True); a.setChecked(self.p.get("duty_view") == vk)
                    a.triggered.connect(lambda _=False, x=vk: (self.p.update(duty_view=x), self.live()))
                a = m.addAction(T("نقله للطرف الآخر")); a.triggered.connect(lambda: (self.p.update(duty_side="start" if self.p.get("duty_side", "end") == "end" else "end"), self.live()))
            spec = next((c for c in self.p["custom"] if c["id"] == key), None)
            if spec is not None:
                cm = m.addMenu(T("اللون"))
                for c in homecustom.COLORS:
                    a = cm.addAction(design2_icon(c), c); a.triggered.connect(lambda _=False, x=c: (spec.update(color=x), self._recreate(key), self.live()))
                a = m.addAction(T("تغيير الاسم…")); a.triggered.connect(lambda: self._rename(spec))
            if self.allow["cards"] and key != "duty":
                m.addSeparator(); a = m.addAction(T("إخفاء")); a.triggered.connect(lambda: self.hide(key))
        else:
            w = next((x for x in self.board()["widgets"] if x["id"] == key), None)
            if w is None:
                return
            cm = m.addMenu(T("اللون"))
            for c in homecustom.COLORS:
                a = cm.addAction(design2_icon(c), c); a.triggered.connect(lambda _=False, x=c: (w["opts"].update(color=x), self._recreate_board(key), self.live()))
            a = m.addAction(T("تغيير الاسم…")); a.triggered.connect(lambda: self._rename(w["opts"], board_key=key))
            m.addSeparator(); a = m.addAction(T("حذف من اللوحة")); a.triggered.connect(lambda: self.hide(key))
        m.exec(gpos)

    def _recreate(self, key):
        """البطاقة المضافة تنبني من جديد بلونها/اسمها الجديد."""
        w = self.win.homebody.custom.pop(key, None)
        if w is not None:
            self.win.homebody.cards.pop(key, None); w.setParent(None); w.deleteLater()

    def _recreate_board(self, key):
        v = self.win.board_view(self.bid); c = v.cards.pop(key, None)
        if c is not None:
            c.setParent(None); c.deleteLater()

    def _rename(self, spec, board_key=None):
        t, ok = QInputDialog.getText(self.win, T("تغيير الاسم"), T("الاسم الجديد:"), text=str(spec.get("title") or ""))
        if ok and t.strip():
            spec["title"] = t.strip()[:40]
            if board_key:
                self._recreate_board(board_key)
            else:
                self._recreate(spec.get("id"))
            self.live()

    # ---- إضافة أداة من المعرض
    def add_widget(self, key, gpos=None):
        if not self.allow["library"]:
            return
        m = homewidgets.meta(key)
        if m is None:
            return
        if key == "shortcuts":
            return self.new_shortcut()
        if self.bid != "home":
            w, h = m["size"]; x = y = None
            if gpos is not None:
                v = self.win.board_view(self.bid); x, y = v.cell_at(v.mapFromGlobal(gpos), w)
            if homeboards.add_widget(self.board(), key, x, y, w, h, {"title": T(m["title"])}) is None:
                return pages.say(self.win, T("وصلت الحد الأقصى لأدوات اللوحة (%d).") % homeboards.MAX_WIDGETS, True, "تعديل الشاشة")
            return self.live()
        hb = self.win.homebody
        lib = homewidgets.lib_spec(key)
        spec = homecustom.clean(lib) if lib else {"wkey": key, "title": T(m["title"])}
        if lib:
            spec["title"] = T(spec["title"])
        tgt = None
        if gpos is not None:
            b = self.layer.block_at(self.layer.mapFromGlobal(gpos))
            if b and hb.row_of(b["key"]) in ("strip", "side", "bottom"):
                tgt = b["key"]
        row = hb.row_of(tgt) if tgt else ("strip" if m["kind"] == "num" else "side")
        narrow = (hb.width() or self.win.width()) < 1480          # النسخ الاحتياطي يختفي وحده بالشاشات الأضيق — ما بياخد مكان
        shown = [k for k in uiprefs.row_order(self.p, row) if self._state(k).get("vis", True) and not (k == "backup" and narrow)]
        cap = hb.row_max(row) if row != "side" else (1 if hb._avail < 620 else hb.row_max(row))
        if row == "strip" and narrow:
            cap = min(cap, 4)                                          # 1366: أربع بطاقات تتّسع بلا قصّ نصوص
        if len(shown) >= cap and tgt is None:
            return pages.say(self.win, T("هذا الصف ممتلئ — اسحب الأداة فوق بطاقة لتحلّ مكانها، أو أخفِ بطاقة أولاً (×)."), True, "تعديل الشاشة")
        spec.update(row=row, size="S" if row == "strip" else "M")
        c = uiprefs.add_custom(self.p, spec)
        if c is None:
            return pages.say(self.win, T("وصلت الحد الأقصى للبطاقات المضافة (%d).") % uiprefs.MAX_CUSTOM, True, "تعديل الشاشة")
        if tgt is not None:
            self._insert_before(row, c["id"], tgt)
            if len(shown) >= cap and tgt != "duty":                 # المكان ممتلئ: الأداة تحلّ محل البطاقة اللي انسحبت فوقها
                self._state(tgt)["vis"] = False
        self.selected = c["id"]; self.live()

    # ---- أيقونات الاختصار
    def _shortcuts_board(self):
        return homeboards.board(self.d, "home") if self.bid == "home" else self.board()

    def new_shortcut(self):
        b = self._shortcuts_board()
        if len(b.get("shortcuts", [])) >= homeboards.MAX_SHORTCUTS:
            return pages.say(self.win, T("وصلت الحد الأقصى للأيقونات (%d).") % homeboards.MAX_SHORTCUTS, True, "تعديل الشاشة")
        d = ShortcutDialog(self.win, self.win.shortcut_actions(), None, self._folders(b))
        if d.exec() and not d.removed:
            homeboards.add_shortcut(b, d.result_spec()); self.live()

    def _folders(self, b):
        return sorted({c.get("folder") for c in b.get("shortcuts", []) if c.get("folder")})

    def edit_shortcut(self, sid, gpos=None):
        b = self._shortcuts_board(); spec = next((c for c in b.get("shortcuts", []) if c["id"] == sid), None)
        if spec is None:
            return
        bar = self.win.homebody.shortcuts if self.bid == "home" else self.win.board_view(self.bid).bar
        tile = next((t for t in bar.tiles if isinstance(t, ShortcutTile) and t.spec.get("id") == sid), None)
        if tile is not None and tile.folder is not None:                       # مجلد: قائمة بأيقوناته
            m = QMenu(self.win); m.setLayoutDirection(self.win.layoutDirection())
            for it in tile.spec["_items"]:
                sub = m.addMenu(T(it["name"]))
                sub.addAction(T("تعديل…")).triggered.connect(lambda _=False, x=it["id"]: self._edit_one(x))
                sub.addAction(T("إخراج من المجلد")).triggered.connect(lambda _=False, x=it["id"]: (homeboards.ungroup(b, x), self.live()))
            return m.exec(gpos or self.win.cursor().pos())
        self._edit_one(sid)

    def _edit_one(self, sid):
        b = self._shortcuts_board(); spec = next((c for c in b.get("shortcuts", []) if c["id"] == sid), None)
        if spec is None:
            return
        d = ShortcutDialog(self.win, self.win.shortcut_actions(), spec, self._folders(b))
        if d.exec():
            if d.removed:
                homeboards.remove_shortcut(b, sid)
            else:
                homeboards.update_shortcut(b, sid, d.result_spec())
            self.live()

    def _drop_shortcut(self, sid, gpos):
        b = self._shortcuts_board(); bar = self.win.homebody.shortcuts if self.bid == "home" else self.win.board_view(self.bid).bar
        t = bar.tile_at(gpos)
        if not isinstance(t, ShortcutTile) or t.spec.get("id") == sid:
            return
        r = QRect(t.mapToGlobal(QPoint(0, 0)), t.size()); inner = r.adjusted(r.width() // 4, 0, -r.width() // 4, 0)
        if inner.contains(gpos):
            homeboards.group_shortcut(b, sid, t.spec["id"], T("مجلد"))
        else:
            homeboards.move_shortcut(b, sid, t.spec["id"])
        self.live()

    # ---- إنهاء
    def reset(self):
        if not pages.ask(self.win, T("رجوع للشكل الأصلي؟ كل التعديلات على هذه الشاشة بتنشال (بعد «حفظ»).")):
            return
        if self.bid == "home":
            lay = self.p.get("layouts", {}); self.p = uiprefs.default(); self.p["layouts"] = lay
            homeboards.board(self.d, "home")["shortcuts"] = []
        else:
            b = self.board(); pre = b.get("preset") or "blank"; tmp = {"boards": []}
            nb = homeboards.add_board(tmp, b["name"], pre) or {"widgets": [], "shortcuts": []}
            b["widgets"], b["shortcuts"] = nb["widgets"], nb["shortcuts"]
        self.selected = ""; self.live()

    def _close(self):
        try:
            self.layer.host.removeEventFilter(self.layer)
        except RuntimeError:
            pass
        for w in (self.layer, self.bar, self.gallery):
            w.hide(); w.setParent(None); w.deleteLater()
        self.win._home_editor = None

    def save(self):
        if self.bid == "home" and self.p != self.p0:
            uiprefs.save(self.repo, self.user, self.p)
        self.d["active"] = self.bid
        homeboards.save(self.repo, self.user, self.d)
        self.win.boards = homeboards.load(self.repo, self.user)
        self._finish()
        try:
            self.repo.audit(self.user.get("username", ""), "تعديل الشاشة الرئيسية")
        except Exception:
            pass

    def cancel(self):
        self.win.boards = self.d0
        if self.bid == "home":
            self.win.apply_ui_prefs(self.p0)
        self._finish(rebuild=True)

    def _finish(self, rebuild=False):
        self._close()
        if self.bid == "home":
            self.win.apply_ui_prefs()
        self.win.refresh_boards(rebuild=True)


def design2_icon(color):
    """مربع لون صغير لقوائم اختيار اللون."""
    from PySide6.QtGui import QIcon, QPixmap
    pm = QPixmap(28, 28); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen); p.setBrush(QColor(color)); p.drawEllipse(3, 3, 22, 22); p.end()
    return QIcon(pm)


# ======================================================================= ألسنة اللوحات بالشريط السفلي
class BoardTabs(QWidget):
    """بمنتصف الشريط السفلي (على الرئيسية فقط): لوحات المستخدم + «لوحة جديدة» + زر «تعديل الشاشة» الواضح."""
    def __init__(self, win):
        super().__init__(); self.win = win; self.h = QHBoxLayout(self); self.h.setContentsMargins(0, 0, 0, 0); self.h.setSpacing(4)
        self.setObjectName("boardtabs"); self._qss(); self.rebuild()

    def _qss(self):
        dk = _dark(); ink, soft = ("#E6EAF7", "rgba(255,255,255,.08)") if dk else (NAVY, "rgba(11,20,48,.06)")
        self.setStyleSheet("QPushButton#btab{background:%s;color:%s;border:none;border-radius:10px;padding:1px 12px;font-size:11.5px;font-weight:800;min-height:20px;max-height:20px}"
                           "QPushButton#btab:checked{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430}"
                           "QPushButton#bedit{background:#0B1430;color:#F3D98B;border:none;border-radius:10px;padding:1px 12px;font-size:11.5px;font-weight:900;min-height:20px;max-height:20px}"
                           "QPushButton#bedit:disabled{background:%s;color:#8A8FA3}" % (soft, ink, soft))

    def rebuild(self):
        while self.h.count():
            it = self.h.takeAt(0); w = it.widget()
            if w is not None:
                w.setParent(None); w.deleteLater()
        d = self.win.boards; act = d.get("active", "home"); self.btns = {}
        from PySide6.QtGui import QIcon
        for b in d["boards"]:
            t = QPushButton(T(b["name"])); t.setObjectName("btab"); t.setCheckable(True); t.setChecked(b["id"] == act); t.setCursor(Qt.PointingHandCursor)
            if b.get("locked"):
                t.setIcon(QIcon(design2.pix("lock", 12, "#B8901F", 2.2))); t.setToolTip(T("لوحة جهّزها المدير لدورك — للعرض فقط"))
            t.clicked.connect(lambda _=False, x=b["id"]: self.win.switch_board(x))
            t.setContextMenuPolicy(Qt.CustomContextMenu); t.customContextMenuRequested.connect(lambda _p, x=b["id"], w=t: self.menu(x, w))
            self.h.addWidget(t); self.btns[b["id"]] = t
        if uiprefs.can(self.win.repo, self.win.user, "layouts"):
            n = QPushButton("+ " + T("لوحة جديدة")); n.setObjectName("btab"); n.setCursor(Qt.PointingHandCursor); n.clicked.connect(lambda: self.new_menu(n)); self.h.addWidget(n)
        self.edit = QPushButton(T("تعديل الشاشة")); self.edit.setObjectName("bedit"); self.edit.setCursor(Qt.PointingHandCursor)
        self.edit.setIcon(QIcon(design2.pix("edit", 12, "#F3D98B", 2.4))); self.edit.clicked.connect(self.win.open_home_editor)
        ab = homeboards.active(d); ok = uiprefs.can_any(self.win.repo, self.win.user) and (not ab.get("locked") or uiprefs.is_admin(self.win.user))
        self.edit.setEnabled(ok); self.edit.setToolTip(T("سحب ونقل وتكبير وإخفاء وإضافة أدوات وأيقونات") if ok else T("المدير لم يسمح لك بتخصيص الواجهة — اطلبها منه."))
        self.h.addSpacing(6); self.h.addWidget(self.edit)

    def new_menu(self, anchor):
        m = QMenu(self.win); m.setLayoutDirection(self.win.layoutDirection())
        for key, name, desc, _w, _s in homeboards.PRESETS:
            a = m.addAction("%s — %s" % (T(name), T(desc))); a.triggered.connect(lambda _=False, k=key, nm=name: self.win.new_board(k, T(nm)))
        m.exec(anchor.mapToGlobal(QPoint(0, -m.sizeHint().height())))

    def menu(self, bid, anchor):
        b = homeboards.board(self.win.boards, bid)
        if b is None:
            return
        m = QMenu(self.win); m.setLayoutDirection(self.win.layoutDirection()); admin = uiprefs.is_admin(self.win.user)
        if bid != "home" and not b.get("locked"):
            m.addAction(T("تغيير الاسم…")).triggered.connect(lambda: self.win.rename_board(bid))
            m.addAction(T("حذف اللوحة")).triggered.connect(lambda: self.win.delete_board(bid))
            if admin:
                m.addSeparator(); m.addAction(T("نشرها لوحة مقفلة لدور…")).triggered.connect(lambda: self.win.publish_board(bid))
        if b.get("locked") and admin:
            m.addAction(T("إلغاء نشرها للدور")).triggered.connect(lambda: self.win.unpublish_board(bid))
        if not m.isEmpty():
            m.exec(anchor.mapToGlobal(QPoint(0, -m.sizeHint().height())))


def role_choices():
    return [(k, v[0]) for k, v in perms.ROLES.items() if k not in ("admin",)]
