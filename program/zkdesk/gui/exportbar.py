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


# ------------------------------------------------------------------ نافذة المعاينة
class PreviewDialog(QDialog):
    """التقرير داخل البرنامج بدون حفظ — ومنها: طباعة، حفظ PDF، Excel، حفظ صورة، تكبير/تصغير."""
    def __init__(self, parent, title, pdf_path, bar=None):
        super().__init__(parent); self.pdf, self.bar, self.zoom = pdf_path, bar, 1.0
        self.setWindowTitle(T("معاينة") + " — " + T(title)); self.setObjectName("previewdlg")
        from . import pages
        pages.fit_window(self, 1180, 820, margin=30, min_w=0, min_h=0)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 0); v.setSpacing(0)
        top = QWidget(); top.setObjectName("prevbar"); top.setProperty("royal_fixed", True)
        top.setStyleSheet("QWidget#prevbar{background:qlineargradient(x1:1,y1:0,x2:0,y2:0,stop:0 #0B1430,stop:1 #1A2A66)}"
                          "QLabel{color:#FFFFFF;font-weight:900;font-size:15px;background:transparent}"
                          "QPushButton{background:rgba(255,255,255,.08);color:#F3D98B;border:1px solid rgba(233,196,106,.45);border-radius:10px;padding:7px 14px;font-weight:800}"
                          "QPushButton:hover{background:rgba(233,196,106,.22)}"
                          "QPushButton#pri{background:#E9C46A;color:#0B1430;border:none}")
        h = QHBoxLayout(top); h.setContentsMargins(16, 10, 16, 10); h.setSpacing(8)
        lab = QLabel("👁  " + T("معاينة") + " · " + T(title)); h.addWidget(lab); h.addStretch()
        self.imgs = pdf_pages(pdf_path, 1100)
        acts = [("🖨  " + T("طباعة"), self.do_print, "pri"), ("📄  " + T("حفظ PDF"), self.do_pdf, ""),
                ("📊  Excel", self.do_xlsx, ""), ("🖼  " + T("حفظ صورة"), self.do_img, ""), ("−", lambda: self.set_zoom(-.15), ""),
                ("+", lambda: self.set_zoom(.15), ""), ("✕  " + T("إغلاق"), self.accept, "")]
        for text, fn, nm in acts:
            b = QPushButton(text); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(fn)
            if nm:
                b.setObjectName(nm)
            if text == "📊  Excel" and not (bar and (bar.src.get("xlsx") or bar.src.get("gen"))):
                b.setEnabled(False); b.setToolTip(T("هذا التقرير ما إله ملف Excel"))
            h.addWidget(b)
        v.addWidget(top)
        self.sc = QScrollArea(); self.sc.setWidgetResizable(True); self.sc.setStyleSheet("QScrollArea{background:#DDE3EE;border:none}")
        self.host = QLabel(); self.host.setAlignment(Qt.AlignHCenter | Qt.AlignTop); self.host.setStyleSheet("background:#DDE3EE;padding:18px")
        self.sc.setWidget(self.host); v.addWidget(self.sc, 1)
        self.pages_lbl = QLabel(T("%d صفحة") % len(self.imgs)); self.pages_lbl.setAlignment(Qt.AlignCenter)
        self.pages_lbl.setStyleSheet("color:#475569;font-weight:800;padding:6px"); v.addWidget(self.pages_lbl)
        self.render()

    def render(self):
        img = stitch(self.imgs)
        if img.isNull():
            self.host.setText(T("ما في محتوى للعرض")); return
        w = int(min(1100, img.width()) * self.zoom)
        self.host.setPixmap(QPixmap.fromImage(img).scaledToWidth(max(200, w), Qt.SmoothTransformation))

    def set_zoom(self, d):
        self.zoom = max(.4, min(2.0, self.zoom + d)); self.render()

    def do_print(self):
        print_pdf(self, self.pdf)

    def do_pdf(self):
        if self.bar:
            self.bar.run("pdf")
        else:
            save_copy(self, self.pdf, "pdf")

    def do_xlsx(self):
        if self.bar:
            self.bar.run("xlsx")

    def do_img(self):
        save_image(self, self.imgs)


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
            elif key == "img":
                save_image(w, pdf_pages(pdf, 1400))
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
        b = QPushButton("  " + text + "  ▾"); b.setObjectName((like.objectName() if like is not None else "") or "exportbar")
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
    for label, key, ok in (("👁  " + T("معاينة على الشاشة"), "view", has_pdf), ("🖨  " + T("طباعة"), "print", has_pdf or src.get("print") is not None),
                           (None, None, True), ("📄  " + T("حفظ PDF"), "pdf", has_pdf), ("📊  Excel", "xlsx", has_x), ("🖼  " + T("حفظ كصورة"), "img", has_pdf)):
        if label is None:
            m.addSeparator(); continue
        a = m.addAction(label, lambda k=key: ctl.run(k)); a.setEnabled(bool(ok))
    m.addSeparator(); hint = m.addAction(T("إذا حدّدت صفوفاً بالجدول، يُصدَّر المحدد فقط")); hint.setEnabled(False)
    b.setMenu(m) if not isinstance(b, pages.ActionTile) else b.clicked.connect(lambda: m.exec(b.mapToGlobal(b.rect().bottomLeft())))
    b._menu = m
    b.setEnabled(any(x.isEnabled() for x in src.values()))
    return b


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
        bar = make_bar(src, title or getattr(root, "_title", "") or root.windowTitle(), g["first"])
        lay = g["lay"]
        if hasattr(lay, "insertWidget"):
            lay.insertWidget(g["idx"], bar)
        else:
            lay.addWidget(bar)
        n += 1
    return n
