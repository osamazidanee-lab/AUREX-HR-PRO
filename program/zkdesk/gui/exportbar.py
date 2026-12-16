"""100.32.0 — زر واحد «تصدير وطباعة» بكل صفحات البرنامج: معاينة على الشاشة، طباعة، حفظ PDF، Excel، حفظ كصورة.

الفكرة: كل صفحة عندها أصلاً أزرار (طباعة / PDF / Excel / تصدير) لكل منها طريقته. بدل إعادة كتابة عشرات المعالجات،
نخفي هذه الأزرار ونضع مكانها زراً واحداً بقائمة. «المعاينة» و«الطباعة» و«الصورة» تأخذ ملف PDF من زر الصفحة نفسه
إلى ملف مؤقت (بلا نافذة حفظ ولا رسائل)، ثم تعرضه داخل البرنامج، أو تطبعه على الطابعة الحقيقية، أو تحفظه صورة.
"""
import os
import re
import tempfile

from PySide6.QtCore import QSettings, QSize, Qt, QTimer
from PySide6.QtGui import QColor, QImage, QPainter, QPixmap
from PySide6.QtWidgets import (QDialog, QFileDialog, QHBoxLayout, QLabel, QMenu, QPushButton, QScrollArea, QVBoxLayout,
                               QWidget)

from ..i18n import T

_NORM = re.compile(r"[^\w\s]", re.UNICODE)
PRINT_T = {"طباعة"}
PDF_T = {"PDF", "تصدير PDF", "حفظ PDF"}
XLSX_T = {"Excel", "تصدير Excel"}
GEN_T = {"تصدير"}
IMG_T = {"صورة"}
BAD_PRINTERS = ("pdf", "xps", "onenote", "fax", "send to")


def _norm(text):
    t = _NORM.sub(" ", str(text or "")).replace("_", " ")
    return " ".join(t.split())


def _kind(btn):
    full = getattr(btn, "text_full", None)
    raw = full() if callable(full) else btn.text()
    for t in (raw.strip(), _norm(raw)):
        for names, kind in ((PRINT_T, "print"), (PDF_T, "pdf"), (XLSX_T, "xlsx"), (GEN_T, "gen"), (IMG_T, "img")):
            if t in names or t in {_norm(T(x)) for x in names} or t in {T(x) for x in names}:
                return kind
    return None


# ------------------------------------------------------------------ أخذ ملف من زر الصفحة بلا نوافذ
def capture(btn, ext):
    """يضغط زر الصفحة وكل «حفظ باسم» يرجع ملفاً مؤقتاً؛ رسائل «تم الحفظ» وفتح الملف تُكتم. يرجع المسار أو None."""
    from . import pages
    fd, path = tempfile.mkstemp(suffix="." + ext, prefix="aurex_"); os.close(fd); os.remove(path)
    flt = "PDF (*.pdf)" if ext == "pdf" else "Excel (*.xlsx)"
    saved = (QFileDialog.getSaveFileName, pages.QUIET[0], pages.IMAGE_MODE[0])
    try:
        from PySide6.QtGui import QDesktopServices
        od = QDesktopServices.openUrl
    except Exception:
        QDesktopServices, od = None, None
    QFileDialog.getSaveFileName = staticmethod(lambda *a, **k: (path, flt))
    pages.QUIET[0] = True; pages.IMAGE_MODE[0] = None
    if QDesktopServices:
        QDesktopServices.openUrl = staticmethod(lambda *a, **k: True)
    try:
        btn.click()
    finally:
        QFileDialog.getSaveFileName, pages.QUIET[0], pages.IMAGE_MODE[0] = saved
        if QDesktopServices:
            QDesktopServices.openUrl = od
    return path if os.path.exists(path) and os.path.getsize(path) > 0 else None


def capture_print(btn):
    """زر «طباعة» الخاص بالصفحة يُوجَّه لملف PDF مؤقت بدل الطابعة (لمعاينة/صورة صفحات ما إلها زر PDF)."""
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    from . import pages
    fd, path = tempfile.mkstemp(suffix=".pdf", prefix="aurex_"); os.close(fd); os.remove(path)
    saved, q = QPrintDialog.exec, pages.QUIET[0]

    def fake(dlg):
        pr = dlg.printer(); pr.setOutputFormat(QPrinter.PdfFormat); pr.setOutputFileName(path); return QDialog.Accepted
    QPrintDialog.exec = fake; pages.QUIET[0] = True
    try:
        btn.click()
    finally:
        QPrintDialog.exec = saved; pages.QUIET[0] = q
    return path if os.path.exists(path) and os.path.getsize(path) > 0 else None


def pdf_pages(path, width=1100):
    """صفحات ملف PDF كصور (QImage)."""
    from PySide6.QtPdf import QPdfDocument
    doc = QPdfDocument(None); doc.load(path); out = []
    for i in range(doc.pageCount()):
        s = doc.pagePointSize(i); h = int(width * s.height() / max(1.0, s.width()))
        img = doc.render(i, QSize(width, h))
        if not img.isNull():
            bg = QImage(img.size(), QImage.Format_RGB32); bg.fill(QColor("#FFFFFF")); p = QPainter(bg); p.drawImage(0, 0, img); p.end()
            out.append(bg)
    doc.close(); return out


def stitch(imgs, gap=16):
    if not imgs:
        return QImage()
    w = max(i.width() for i in imgs); h = sum(i.height() for i in imgs) + gap * (len(imgs) - 1)
    out = QImage(w, h, QImage.Format_RGB32); out.fill(QColor("#DDE3EE")); p = QPainter(out); y = 0
    for i in imgs:
        p.drawImage(0, y, i); y += i.height() + gap
    p.end(); return out


# ------------------------------------------------------------------ الطابعة الحقيقية
def pick_printer(printer):
    """يختار الطابعة المحفوظة، وإلا أول طابعة حقيقية (مش «Microsoft Print to PDF» ولا XPS ولا OneNote)."""
    from PySide6.QtPrintSupport import QPrinterInfo
    names = [i.printerName() for i in QPrinterInfo.availablePrinters()]
    saved = QSettings("AUREX", "HRPRO").value("print/printer", "")
    real = [n for n in names if not any(b in n.lower() for b in BAD_PRINTERS)]
    want = saved if saved in names else (QPrinterInfo.defaultPrinterName() if QPrinterInfo.defaultPrinterName() in real else (real[0] if real else ""))
    if want:
        printer.setPrinterName(want)
    return want


def print_pdf(parent, path):
    """يطبع ملف PDF على الطابعة: نافذة اختيار الطابعة، الحقيقية مختارة مسبقاً، وتُحفظ للمرة القادمة."""
    from PySide6.QtPrintSupport import QPrintDialog, QPrinter
    from . import pages
    pr = QPrinter(QPrinter.HighResolution); pick_printer(pr)
    dlg = QPrintDialog(pr, parent); dlg.setWindowTitle(T("طباعة"))
    if pages.SYNC or dlg.exec() != QPrintDialog.Accepted:
        return False
    name = pr.printerName()
    if any(b in name.lower() for b in BAD_PRINTERS):
        pages.say(parent, T("الطابعة المختارة «%s» مش طابعة حقيقية — بتحفظ ملف بدل ما تطبع. اختار طابعتك من القائمة.") % name)
    else:
        QSettings("AUREX", "HRPRO").setValue("print/printer", name)
    imgs = pdf_pages(path, 2000)
    p = QPainter(pr)
    try:
        for n, img in enumerate(imgs):
            if n:
                pr.newPage()
            r = p.viewport(); sz = img.size().scaled(r.size(), Qt.KeepAspectRatio)
            p.drawImage(r.x(), r.y(), img.scaled(sz, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    finally:
        p.end()
    return True


# ------------------------------------------------------------------ نافذة المعاينة (100.33.0: صفحة معاينة الطباعة)
def print_images(printer, imgs, pages=None, gray=False):
    """يطبع صور الصفحات على طابعة مضبوطة مسبقاً (بدون نافذة). pages: أرقام الصفحات (من 0) أو None للكل."""
    idx = list(range(len(imgs))) if pages is None else [k for k in pages if 0 <= k < len(imgs)]
    if not idx:
        return 0
    p = QPainter(printer)
    try:
        for n, k in enumerate(idx):
            if n:
                printer.newPage()
            img = imgs[k].convertToFormat(QImage.Format_Grayscale8) if gray else imgs[k]
            r = p.viewport(); sz = img.size().scaled(r.size(), Qt.KeepAspectRatio)
            p.drawImage(r.x() + (r.width() - sz.width()) // 2, r.y(), img.scaled(sz, Qt.KeepAspectRatio, Qt.SmoothTransformation))
    finally:
        p.end()
    return len(idx)


class PreviewDialog(QDialog):
    """صفحة معاينة الطباعة (التصميم ١٠): الورقة زي ما رح تطلع بالضبط، صفحة صفحة مع مصغّرات، وعلى الجنب إعدادات
    الطباعة (الطابعة، الاتجاه، النسخ، الصفحات، ملوّن/أبيض وأسود) وزر «اطبع الآن» — ومنها PDF و Excel وفتح كصورة."""
    def __init__(self, parent, title, pdf_path, bar=None):
        super().__init__(parent); self.pdf, self.bar, self.zoom, self.cur = pdf_path, bar, 1.0, 0
        self.title = T(title)
        self.setWindowTitle(T("معاينة قبل الطباعة") + " — " + self.title); self.setObjectName("previewdlg")
        from . import pages
        pages.fit_window(self, 1360, 860, margin=24, min_w=0, min_h=0)
        self.imgs = pdf_pages(pdf_path, 1400)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        top = QWidget(); top.setObjectName("prevbar"); top.setProperty("royal_fixed", True)
        top.setStyleSheet("QWidget#prevbar{background:qlineargradient(x1:1,y1:0,x2:0,y2:0,stop:0 #0B1430,stop:1 #1A2A66);border-bottom:2px solid #C99A2E}"
                          "QLabel{color:#FFFFFF;font-weight:900;font-size:16px;background:transparent}QLabel#sub{color:#C9D1E8;font-size:12px;font-weight:700}"
                          "QPushButton{background:rgba(255,255,255,.08);color:#F3D98B;border:1px solid rgba(233,196,106,.45);border-radius:11px;padding:8px 14px;font-weight:800}"
                          "QPushButton:hover{background:rgba(233,196,106,.22)}QPushButton:disabled{color:#64748B;border-color:#334155}"
                          "QPushButton#pri{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none}"
                          "QPushButton#close{background:#B91C1C;color:#FFFFFF;border:none}")
        h = QHBoxLayout(top); h.setContentsMargins(16, 10, 16, 10); h.setSpacing(8)
        tv = QVBoxLayout(); tv.setSpacing(0); tv.addWidget(QLabel("👁  " + T("معاينة قبل الطباعة")))
        sub = QLabel("%s · %s" % (self.title, T("%d صفحة") % len(self.imgs))); sub.setObjectName("sub"); tv.addWidget(sub); h.addLayout(tv); h.addStretch()
        self.zl = QLabel("100%"); self.zl.setStyleSheet("color:#FFFFFF;font-size:13px")
        acts = [("−", lambda: self.set_zoom(-.15), ""), (None, None, None), ("+", lambda: self.set_zoom(.15), ""),
                ("⤢  " + T("ملء العرض"), self.fit_width, ""), ("🖨  " + T("طباعة"), self.do_print, "pri"), ("📄  PDF", self.do_pdf, ""),
                ("🖼  " + T("صورة"), self.do_img, ""), ("📊  Excel", self.do_xlsx, ""), ("✕  " + T("إغلاق"), self.accept, "close")]
        for text, fn, nm in acts:
            if text is None:
                h.addWidget(self.zl); continue
            b = QPushButton(text); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(fn)
            if nm:
                b.setObjectName(nm)
            if text == "📊  Excel" and not (bar and (bar.src.get("xlsx") or bar.src.get("gen"))):
                b.setEnabled(False); b.setToolTip(T("هذا التقرير ما إله ملف Excel"))
            h.addWidget(b)
        v.addWidget(top)
        body = QHBoxLayout(); body.setContentsMargins(0, 0, 0, 0); body.setSpacing(0); v.addLayout(body, 1)
        body.addWidget(self._settings())
        mid = QVBoxLayout(); mid.setContentsMargins(0, 0, 0, 0); mid.setSpacing(0)
        self.sc = QScrollArea(); self.sc.setWidgetResizable(True); self.sc.setStyleSheet("QScrollArea{background:#2B3245;border:none}")
        self.host = QLabel(); self.host.setAlignment(Qt.AlignHCenter | Qt.AlignTop); self.host.setStyleSheet("background:#2B3245;padding:22px")
        self.sc.setWidget(self.host); mid.addWidget(self.sc, 1)
        nav = QWidget(); nav.setStyleSheet("background:#2B3245"); nh = QHBoxLayout(nav); nh.setContentsMargins(10, 6, 10, 10); nh.addStretch()
        self.prev_b, self.next_b = QPushButton("‹ " + T("السابقة")), QPushButton(T("التالية") + " ›")
        self.page_lbl = QLabel(); self.page_lbl.setStyleSheet("color:#FFFFFF;font-weight:900;font-size:14px;background:#0B1430;border:1px solid #C99A2E;border-radius:10px;padding:5px 16px")
        for b in (self.prev_b, self.next_b):
            b.setStyleSheet("QPushButton{background:rgba(255,255,255,.08);color:#FFFFFF;border:1px solid rgba(255,255,255,.2);border-radius:10px;padding:6px 14px;font-weight:800}")
        self.prev_b.clicked.connect(lambda: self.go(self.cur - 1)); self.next_b.clicked.connect(lambda: self.go(self.cur + 1))
        nh.addWidget(self.prev_b); nh.addWidget(self.page_lbl); nh.addWidget(self.next_b); nh.addStretch(); mid.addWidget(nav)
        mw = QWidget(); mw.setLayout(mid); body.addWidget(mw, 1)
        body.addWidget(self._thumbs())
        self.render()

    # ---- إعدادات الطباعة (الجنب)
    def _settings(self):
        from PySide6.QtPrintSupport import QPrinter, QPrinterInfo
        from PySide6.QtWidgets import QButtonGroup, QComboBox, QFrame, QSpinBox
        w = QFrame(); w.setObjectName("prevset"); w.setFixedWidth(300); w.setProperty("royal_fixed", True)
        w.setStyleSheet("QFrame#prevset{background:#FFFFFF}QLabel{background:transparent;color:#334155;font-weight:800}"
                        "QPushButton[seg=\"1\"]{background:#FFFFFF;border:1.5px solid #D6DDEB;border-radius:11px;padding:8px;font-weight:900;color:#334155}"
                        "QPushButton[seg=\"1\"]:checked{background:#0B1430;color:#F3D98B;border-color:#0B1430}")
        v = QVBoxLayout(w); v.setContentsMargins(16, 16, 16, 16); v.setSpacing(10)
        t = QLabel("⚙️  " + T("إعدادات الطباعة")); t.setStyleSheet("color:#8A6A1E;font-size:15px;font-weight:900"); v.addWidget(t)
        v.addWidget(QLabel(T("الطابعة")))
        self.printer = QComboBox(); names = [i.printerName() for i in QPrinterInfo.availablePrinters()]
        self.printer.addItems(names or [T("(ما في طابعة)")])
        pr = QPrinter(); want = pick_printer(pr)
        if want in names:
            self.printer.setCurrentText(want)
        v.addWidget(self.printer)
        self.pr_state = QLabel(); self.pr_state.setStyleSheet("font-size:12px;font-weight:800"); v.addWidget(self.pr_state)
        self.printer.currentTextChanged.connect(self._pr_state); self._pr_state()

        def seg(label, opts, default):
            v.addWidget(QLabel(T(label))); row = QHBoxLayout(); g = QButtonGroup(w); g.setExclusive(True)
            for k, (key, txt) in enumerate(opts):
                b = QPushButton(T(txt)); b.setCheckable(True); b.setProperty("seg", "1"); b.setCursor(Qt.PointingHandCursor)
                b.setChecked(key == default); g.addButton(b, k); b.setProperty("key", key); row.addWidget(b)
            v.addLayout(row); return g
        land = bool(self.imgs) and self.imgs[0].width() > self.imgs[0].height()
        self.g_or = seg("اتجاه الورقة", (("land", "▭ عرضي"), ("port", "▯ طولي")), "land" if land else "port")
        r2 = QHBoxLayout(); c1 = QVBoxLayout(); c1.addWidget(QLabel(T("الورق"))); self.paper = QComboBox(); self.paper.addItems(["A4", "A3", "Letter"]); c1.addWidget(self.paper)
        c2 = QVBoxLayout(); c2.addWidget(QLabel(T("النسخ"))); self.copies = QSpinBox(); self.copies.setRange(1, 99); c2.addWidget(self.copies)
        r2.addLayout(c1); r2.addLayout(c2); v.addLayout(r2)
        self.g_pg = seg("الصفحات", (("all", "الكل"), ("cur", "الحالية"), ("rng", "من–لـ")), "all")
        rr = QHBoxLayout(); self.p1, self.p2 = QSpinBox(), QSpinBox()
        for sp in (self.p1, self.p2):
            sp.setRange(1, max(1, len(self.imgs)))
        self.p2.setValue(max(1, len(self.imgs))); rr.addWidget(QLabel(T("من"))); rr.addWidget(self.p1); rr.addWidget(QLabel(T("لـ"))); rr.addWidget(self.p2)
        self.rng_w = QWidget(); self.rng_w.setLayout(rr); self.rng_w.setVisible(False); v.addWidget(self.rng_w)
        self.g_pg.buttonToggled.connect(lambda *_: (self.rng_w.setVisible(self.g_pg.checkedButton().property("key") == "rng"), self._count()))
        for sp in (self.p1, self.p2):
            sp.valueChanged.connect(lambda *_: self._count())
        self.g_col = seg("الألوان", (("color", "ملوّن"), ("gray", "أبيض وأسود")), "color")
        self.g_col.buttonToggled.connect(lambda *_: self.render())
        tip = QLabel("💡 " + T("أي تغيير هون بيبان على الورقة قبل ما تطبع")); tip.setWordWrap(True)
        tip.setStyleSheet("background:#F1F4FA;color:#64748B;border-radius:12px;padding:10px;font-weight:700;font-size:12px"); v.addStretch(); v.addWidget(tip)
        self.go_btn = QPushButton(); self.go_btn.setMinimumHeight(50); self.go_btn.setCursor(Qt.PointingHandCursor)
        self.go_btn.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none;border-radius:14px;font-size:16px;font-weight:900}")
        self.go_btn.clicked.connect(self.print_now); v.addWidget(self.go_btn); self._count()
        return w

    def _pr_state(self, *_):
        n = self.printer.currentText().lower()
        if not n or n.startswith("("):
            self.pr_state.setText("● " + T("ما في طابعة متصلة")); self.pr_state.setStyleSheet("color:#B91C1C;font-size:12px;font-weight:800")
        elif any(b in n for b in BAD_PRINTERS):
            self.pr_state.setText("⚠ " + T("هاي مش طابعة حقيقية — بتحفظ ملف")); self.pr_state.setStyleSheet("color:#B45309;font-size:12px;font-weight:800")
        else:
            self.pr_state.setText("● " + T("جاهزة")); self.pr_state.setStyleSheet("color:#16A34A;font-size:12px;font-weight:800")

    def _pages(self):
        k = self.g_pg.checkedButton().property("key")
        if k == "cur":
            return [self.cur]
        if k == "rng":
            a, b = sorted((self.p1.value(), self.p2.value()))
            return list(range(a - 1, b))
        return list(range(len(self.imgs)))

    def _count(self):
        if hasattr(self, "go_btn"):
            n = len(self._pages()) * self.copies.value()
            self.go_btn.setText("🖨  " + T("اطبع الآن (%d صفحة)") % n)

    def _thumbs(self):
        from PySide6.QtWidgets import QFrame
        w = QFrame(); w.setFixedWidth(150); w.setStyleSheet("QFrame{background:#20263A}QLabel{color:#C9D1E8;font-weight:800;background:transparent}")
        v = QVBoxLayout(w); v.setContentsMargins(10, 14, 10, 10); v.setSpacing(6)
        v.addWidget(QLabel(T("الصفحات")), 0, Qt.AlignHCenter)
        host = QWidget(); hv = QVBoxLayout(host); hv.setContentsMargins(0, 0, 0, 0); hv.setSpacing(8); self.thumbs = []
        for k, img in enumerate(self.imgs[:60]):
            b = QPushButton(); b.setIcon(QPixmap.fromImage(img.scaledToWidth(112, Qt.SmoothTransformation))); b.setIconSize(QSize(112, int(112 * img.height() / max(1, img.width()))))
            b.setCursor(Qt.PointingHandCursor); b.clicked.connect(lambda _=False, k=k: self.go(k)); hv.addWidget(b); self.thumbs.append(b)
            n = QLabel(str(k + 1)); n.setAlignment(Qt.AlignCenter); hv.addWidget(n)
        hv.addStretch()
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(host); sc.setFrameShape(QFrame.NoFrame); sc.setStyleSheet("QScrollArea{background:transparent}")
        v.addWidget(sc, 1); return w

    def go(self, k):
        if self.imgs:
            self.cur = max(0, min(len(self.imgs) - 1, k)); self.render()

    def render(self):
        if not self.imgs:
            self.host.setText(T("ما في محتوى للعرض")); self.page_lbl.setText("0 / 0"); return
        img = self.imgs[self.cur]
        if getattr(self, "g_col", None) is not None and self.g_col.checkedButton().property("key") == "gray":
            img = img.convertToFormat(QImage.Format_Grayscale8)
        avail = max(400, self.sc.viewport().width() - 60) if self.isVisible() else 1000
        w = int(min(avail, 1000) * self.zoom)
        self.host.setPixmap(QPixmap.fromImage(img).scaledToWidth(max(200, w), Qt.SmoothTransformation))
        self.page_lbl.setText("%d / %d" % (self.cur + 1, len(self.imgs))); self.zl.setText("%d%%" % round(self.zoom * 100))
        self.prev_b.setEnabled(self.cur > 0); self.next_b.setEnabled(self.cur < len(self.imgs) - 1)
        for k, b in enumerate(getattr(self, "thumbs", [])):
            b.setStyleSheet("QPushButton{border:%s;border-radius:4px;background:#FFFFFF;padding:0}" % ("3px solid #C99A2E" if k == self.cur else "1px solid #334155"))

    def showEvent(self, e):
        super().showEvent(e); QTimer.singleShot(0, self.render)

    def set_zoom(self, d):
        self.zoom = max(.4, min(2.5, self.zoom + d)); self.render()

    def fit_width(self):
        self.zoom = 1.0; self.render()

    def keyPressEvent(self, e):
        if e.key() in (Qt.Key_PageDown, Qt.Key_Right if self.layoutDirection() == Qt.LeftToRight else Qt.Key_Left):
            return self.go(self.cur + 1)
        if e.key() in (Qt.Key_PageUp, Qt.Key_Left if self.layoutDirection() == Qt.LeftToRight else Qt.Key_Right):
            return self.go(self.cur - 1)
        super().keyPressEvent(e)

    def print_now(self):
        """طباعة مباشرة بالإعدادات المختارة — بدون نافذة ويندوز."""
        from PySide6.QtGui import QPageLayout, QPageSize
        from PySide6.QtPrintSupport import QPrinter
        from . import pages
        name = self.printer.currentText()
        if not name or name.startswith("("):
            return pages.say(self, "ما في طابعة متصلة بالجهاز.", True)
        pr = QPrinter(QPrinter.HighResolution); pr.setPrinterName(name); pr.setCopyCount(self.copies.value())
        pr.setPageOrientation(QPageLayout.Landscape if self.g_or.checkedButton().property("key") == "land" else QPageLayout.Portrait)
        pr.setPageSize(QPageSize({"A3": QPageSize.A3, "Letter": QPageSize.Letter}.get(self.paper.currentText(), QPageSize.A4)))
        gray = self.g_col.checkedButton().property("key") == "gray"
        pr.setColorMode(QPrinter.GrayScale if gray else QPrinter.Color)
        if pages.SYNC:
            pages.LAST_MSG.append(("print_now", name, self._pages()))
            return
        n = print_images(pr, self.imgs, self._pages(), gray)
        if not any(b in name.lower() for b in BAD_PRINTERS):
            QSettings("AUREX", "HRPRO").setValue("print/printer", name)
        pages.say(self, T("انبعتت %d صفحة للطابعة «%s».") % (n, name))

    def do_print(self):
        self.print_now()

    def do_pdf(self):
        if self.bar:
            self.bar.run("pdf")
        else:
            save_copy(self, self.pdf, "pdf")

    def do_xlsx(self):
        if self.bar:
            self.bar.run("xlsx")

    def do_img(self):
        ImageViewer(self, self.title, self.imgs).exec()


class ImageViewer(QDialog):
    """«فتح كصورة» (التصميم ١١): الصورة جوّا البرنامج — تكبير/تصغير بالعجلة، سحب، نسخ، طباعة، حفظ."""
    def __init__(self, parent, title, imgs):
        super().__init__(parent); self.img = stitch(imgs, 24); self.imgs, self.zoom = imgs, 0.75
        self.setWindowTitle(T("صورة") + " — " + T(title))
        from . import pages
        pages.fit_window(self, 1280, 820, margin=30, min_w=0, min_h=0)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        top = QWidget(); top.setObjectName("imgbar"); top.setProperty("royal_fixed", True)
        top.setStyleSheet("QWidget#imgbar{background:qlineargradient(x1:1,y1:0,x2:0,y2:0,stop:0 #0B1430,stop:1 #1A2A66)}"
                          "QLabel{color:#FFFFFF;font-weight:900;background:transparent}QLabel#sz{color:#C9D1E8;font-size:12px}"
                          "QPushButton{background:rgba(255,255,255,.08);color:#F3D98B;border:1px solid rgba(233,196,106,.45);border-radius:11px;padding:8px 14px;font-weight:800}"
                          "QPushButton#pri{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none}"
                          "QPushButton#close{background:#B91C1C;color:#FFFFFF;border:none}")
        h = QHBoxLayout(top); h.setContentsMargins(16, 10, 16, 10); h.setSpacing(8)
        h.addWidget(QLabel("🖼  %s.png" % T(title)))
        sz = QLabel("%d×%d" % (self.img.width(), self.img.height())); sz.setObjectName("sz"); h.addWidget(sz); h.addStretch()
        self.zl = QLabel(); self.zl.setStyleSheet("color:#FFFFFF")
        for text, fn, nm in (("−", lambda: self.set_zoom(-.15), ""), (None, None, None), ("+", lambda: self.set_zoom(.15), ""),
                             ("📋  " + T("نسخ"), self.copy, ""), ("🖨  " + T("طباعة"), self.print_, ""),
                             ("💾  " + T("حفظ الصورة"), self.save, "pri"), ("✕", self.accept, "close")):
            if text is None:
                h.addWidget(self.zl); continue
            b = QPushButton(text); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(fn)
            if nm:
                b.setObjectName(nm)
            h.addWidget(b)
        v.addWidget(top)
        self.sc = QScrollArea(); self.sc.setWidgetResizable(True); self.sc.setAlignment(Qt.AlignCenter)
        self.sc.setStyleSheet("QScrollArea{background:#EEF1F7;border:none}")
        self.lab = QLabel(); self.lab.setAlignment(Qt.AlignCenter); self.lab.setStyleSheet("background:#EEF1F7;padding:20px")
        self.sc.setWidget(self.lab); v.addWidget(self.sc, 1)
        hint = QLabel(T("عجلة الماوس مع Ctrl للتكبير والتصغير · نقرتين = الحجم الحقيقي")); hint.setStyleSheet("color:#64748B;font-weight:800;padding:8px 16px")
        v.addWidget(hint); self.lab.installEventFilter(self); self.sc.viewport().installEventFilter(self); self.render()

    def eventFilter(self, o, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.Wheel and (e.modifiers() & Qt.ControlModifier):
            self.set_zoom(.1 if e.angleDelta().y() > 0 else -.1); return True
        if e.type() == QEvent.MouseButtonDblClick:
            self.zoom = 1.0 if abs(self.zoom - 1.0) > .01 else .75; self.render(); return True
        return False

    def render(self):
        if self.img.isNull():
            self.lab.setText(T("ما في محتوى للعرض")); return
        self.lab.setPixmap(QPixmap.fromImage(self.img).scaledToWidth(max(100, int(self.img.width() * self.zoom)), Qt.SmoothTransformation))
        self.zl.setText("%d%%" % round(self.zoom * 100))

    def set_zoom(self, d):
        self.zoom = max(.15, min(3.0, self.zoom + d)); self.render()

    def copy(self):
        from PySide6.QtWidgets import QApplication
        from . import pages
        QApplication.clipboard().setImage(self.img); pages.say(self, "انسخت الصورة — الصقها بأي مكان (واتساب، إيميل، وورد).")

    def save(self):
        save_image(self, self.imgs)

    def print_(self):
        from PySide6.QtPrintSupport import QPrintDialog, QPrinter
        from . import pages
        pr = QPrinter(QPrinter.HighResolution); pick_printer(pr)
        if pages.SYNC or QPrintDialog(pr, self).exec() != QPrintDialog.Accepted:
            return
        print_images(pr, self.imgs)


def save_copy(parent, src, ext):
    import shutil
    from . import pages
    path, _ = QFileDialog.getSaveFileName(parent, T("حفظ"), "report." + ext, "PDF (*.pdf)" if ext == "pdf" else "*." + ext)
    if path:
        path = path if path.lower().endswith("." + ext) else path + "." + ext
        shutil.copyfile(src, path); pages.say(parent, T("تم الحفظ:") + "\n" + path)


def save_image(parent, imgs):
    from . import pages
    img = stitch(imgs)
    if img.isNull():
        return pages.say(parent, "ما في محتوى للحفظ", True)
    path, _ = QFileDialog.getSaveFileName(parent, T("حفظ صورة"), "report.png", "PNG (*.png);;JPEG (*.jpg)")
    if path:
        path = path if path.lower().endswith((".png", ".jpg", ".jpeg")) else path + ".png"
        if img.save(path):
            pages.say(parent, T("تم الحفظ:") + "\n" + path)
        else:
            pages.say(parent, "تعذّر حفظ الصورة", True)


# ------------------------------------------------------------------ الزر الموحّد
class ExportCtl:
    """منطق زر «تصدير وطباعة»: src = {نوع: زر الصفحة المخفي} — print/pdf/xlsx/gen."""
    def __init__(self, button, src, title=""):
        self.button, self.src, self.title = button, src, title or ""

    def _pdf_src(self):
        return self.src.get("pdf") or self.src.get("gen")

    def run(self, key):
        from . import pages
        w = self.button
        if key == "pdf" and self._pdf_src() is not None:
            return self._pdf_src().click()
        if key == "xlsx":
            b = self.src.get("xlsx")
            if b is not None:
                return b.click()
            g = self.src.get("gen")
            if g is not None:                       # زر «تصدير» العام: نافذة الحفظ نفسها بصيغة Excel فقط
                saved = QFileDialog.getSaveFileName

                def only_xlsx(*a, **k):
                    path, _ = saved(a[0] if a else None, T("تصدير Excel"), a[2] if len(a) > 2 else "report", "Excel (*.xlsx)")
                    if path and not path.lower().endswith(".xlsx"):
                        path += ".xlsx"
                    return path, "Excel (*.xlsx)"
                QFileDialog.getSaveFileName = staticmethod(only_xlsx)
                try:
                    g.click()
                finally:
                    QFileDialog.getSaveFileName = saved
            return
        src = self._pdf_src()
        if key == "print" and src is None and self.src.get("print") is not None:
            return self.src["print"].click()
        pdf = None
        for cand in (src, self.src.get("xlsx")):            # «تصدير Excel» كثير منها يقبل PDF من نفس نافذة الحفظ
            if cand is not None and not pdf:
                pdf = capture(cand, "pdf")
                if pdf and not _is_pdf(pdf):
                    _rm(pdf); pdf = None
        if not pdf and key != "print" and self.src.get("print") is not None:
            pdf = capture_print(self.src["print"])
        if not pdf:
            if key == "print" and self.src.get("print") is not None:
                return self.src["print"].click()
            return pages.say(w, "ما في بيانات بهذا التقرير الآن، أو التقرير ما بيدعم هاي الطريقة.", True)
        try:
            if key == "view":
                if pages.SYNC:
                    pages.LAST_MSG.append(("preview", pdf, False))
                else:
                    PreviewDialog(w.window(), self.title or T("تقرير"), pdf, self).exec()
            elif key == "print":
                print_pdf(w, pdf)
            elif key == "img":                                 # 100.33.0: «فتح كصورة» جوّا البرنامج (ومنها حفظ/نسخ/طباعة)
                if pages.SYNC:
                    pages.LAST_MSG.append(("image", pdf, False))
                else:
                    ImageViewer(w.window(), self.title or T("تقرير"), pdf_pages(pdf, 1400)).exec()
            elif key == "pdf":
                save_copy(w, pdf, "pdf")
        finally:
            _TEMPS.add(pdf)
            QTimer.singleShot(60000, lambda: os.path.exists(pdf) and _rm(pdf))


def make_bar(src, title="", like=None):
    """ينشئ زر «تصدير وطباعة ▾» بشكل زر الصفحة الأصلي (بلاطة كبيرة أو زر عادي) مع القائمة."""
    from . import pages
    text = T("تصدير وطباعة")
    if isinstance(like, pages.ActionTile):
        b = pages.ActionTile("تصدير وطباعة", "print")
    else:
        b = QPushButton("  " + text.replace("&", "&&") + "  ▾"); b.setObjectName((like.objectName() if like is not None else "") or "exportbar")
        if like is not None and like.styleSheet():
            b.setStyleSheet(like.styleSheet())
        try:
            from . import theme
            b.setIcon(theme.lux("print", 20)); b.setIconSize(QSize(20, 20))
        except Exception:
            pass
        if like is not None and like.minimumHeight():
            b.setMinimumHeight(like.minimumHeight())
        if like is not None and like.maximumHeight() < 1000:
            b.setFixedHeight(like.maximumHeight())
    b.setCursor(Qt.PointingHandCursor); b.setProperty("exportbar", True); b.setToolTip(T("معاينة، طباعة، PDF، Excel، صورة"))
    ctl = ExportCtl(b, src, title); b._eb = ctl
    m = QMenu(b); m.setLayoutDirection(Qt.RightToLeft if T("طباعة") == "طباعة" else Qt.LeftToRight)
    has_pdf = bool(src.get("pdf") or src.get("gen") or src.get("xlsx") or src.get("print")); has_x = bool(src.get("xlsx") or src.get("gen"))
    for label, key, ok in (("👁  " + T("معاينة قبل الطباعة"), "view", has_pdf), ("🖨  " + T("طباعة"), "print", has_pdf or src.get("print") is not None),
                           (None, None, True), ("📄  " + T("حفظ PDF"), "pdf", has_pdf), ("📊  Excel", "xlsx", has_x), ("🖼  " + T("فتح كصورة"), "img", has_pdf)):
        if label is None:
            m.addSeparator(); continue
        a = m.addAction(label, lambda k=key: ctl.run(k)); a.setEnabled(bool(ok))
    m.addSeparator(); hint = m.addAction(T("إذا حدّدت صفوفاً بالجدول، يُصدَّر المحدد فقط")); hint.setEnabled(False)
    b.setMenu(m) if not isinstance(b, pages.ActionTile) else b.clicked.connect(lambda: m.exec(b.mapToGlobal(b.rect().bottomLeft())))
    b._menu = m
    b.setEnabled(any(x.isEnabled() for x in src.values()))
    return b


def make_split(src, title="", like=None):
    """100.33.0: أزرار ظاهرة جنب بعض بدل القائمة (كشف الرواتب — التصميم ٩): معاينة · طباعة · PDF · فتح كصورة · Excel."""
    host = QWidget(); host.setProperty("exportbar", True); h = QHBoxLayout(host); h.setContentsMargins(0, 0, 0, 0); h.setSpacing(6)
    ctl = ExportCtl(host, src, title); host._eb = ctl
    has_pdf = bool(src.get("pdf") or src.get("gen") or src.get("xlsx") or src.get("print")); has_x = bool(src.get("xlsx") or src.get("gen"))
    look = {"view": "QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none}",
            "print": "QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0B1430,stop:1 #1A2A66);color:#F3D98B;border:1px solid #B8901F}",
            "pdf": "QPushButton{background:#FEF2F2;color:#B91C1C;border:1.5px solid #FECACA}",
            "img": "QPushButton{background:#EFF6FF;color:#1D4ED8;border:1.5px solid #BFDBFE}",
            "xlsx": "QPushButton{background:#F0FDF4;color:#166534;border:1.5px solid #BBF7D0}"}
    for key, label, ok in (("view", "👁  " + T("معاينة قبل الطباعة"), has_pdf), ("print", "🖨  " + T("طباعة"), has_pdf or src.get("print") is not None),
                           ("pdf", "📄  PDF", has_pdf), ("img", "🖼  " + T("فتح كصورة"), has_pdf), ("xlsx", "📊  Excel", has_x)):
        b = QPushButton(label); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(40); b.setProperty("royal_fixed", True); b.setProperty("perm", "export")
        b.setStyleSheet(look[key].replace("}", ";border-radius:12px;padding:0 14px;font-weight:900}", 1)); b.setEnabled(bool(ok))
        b.clicked.connect(lambda _=False, k=key: ctl.run(k)); h.addWidget(b)
    return host


_TEMPS = set()


def _rm(p):
    _TEMPS.discard(p)
    try:
        os.remove(p)
    except OSError:
        pass


def _rm_all():
    for p in list(_TEMPS):
        _rm(p)


import atexit as _atexit                                  # noqa: E402
_atexit.register(_rm_all)                                 # 100.32.1: ملفات المعاينة المؤقتة (فيها رواتب أحياناً) ما بتضل بعد إغلاق البرنامج


def _spot(b):
    """التخطيط المباشر الذي يحتوي الزر (يبحث من ويدجت الأب نزولاً) + موقعه فيه."""
    from . import hrplus
    w = b.parentWidget()
    while w is not None:
        if w.layout() is not None:
            r = hrplus._find_layout(w.layout(), b)
            if r:
                return r
        w = w.parentWidget() if w.layout() is None else None
    return None


def _is_pdf(path):
    try:
        with open(path, "rb") as f:
            return f.read(5) == b"%PDF-"
    except OSError:
        return False


def unify(root, title=""):
    """يجمع أزرار الطباعة/PDF/Excel/التصدير بكل تخطيط داخل root تحت زر واحد. آمن للاستدعاء أكثر من مرة."""
    if not root.layout():
        return 0
    groups = {}
    for b in root.findChildren(QPushButton):
        if b.property("exportbar") or b.property("eb_done"):
            continue
        k = _kind(b)
        if not k:
            continue
        spot = _spot(b)
        if not spot:
            continue
        lay, idx = spot
        g = groups.setdefault(id(lay), {"lay": lay, "idx": idx, "src": {}, "first": b})
        if idx < g["idx"]:
            g["idx"], g["first"] = idx, b
        g["src"].setdefault(k, b)
    n = 0
    for g in groups.values():
        src = g["src"]
        if not (src.get("pdf") or src.get("gen") or src.get("xlsx")):
            continue                                       # «طباعة» وحدها (خطاب/قسيمة) تبقى كما هي
        for k, b in list(src.items()):
            b.setProperty("eb_done", True); b.hide()
        for b in root.findChildren(QPushButton):          # أزرار «صورة» القديمة بنفس التخطيط
            if _kind(b) == "img" and _spot(b) and _spot(b)[0] is g["lay"]:
                b.setProperty("eb_done", True); b.hide()
        src.pop("img", None)
        maker = make_split if getattr(root, "_eb_split", False) else make_bar
        bar = maker(src, title or getattr(root, "_title", "") or root.windowTitle(), g["first"])
        lay = g["lay"]
        if hasattr(lay, "insertWidget"):
            lay.insertWidget(g["idx"], bar)
        else:
            lay.addWidget(bar)
        n += 1
    return n
