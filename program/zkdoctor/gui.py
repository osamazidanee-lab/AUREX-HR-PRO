"""واجهة ZK Doctor الزجاجية: فحص بنقرة، بطاقات نتائج ملوّنة، إصلاح آمن، تقرير تشخيص."""
import math, os, subprocess, sys, threading
from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QLineEdit, QMainWindow, QMessageBox, QPushButton, QScrollArea, QVBoxLayout, QWidget)
from zkdesk.gui import theme
from zkdesk.gui.bg import AnimatedBackground
from . import VERSION, checks as C

COL = {C.OK: ("#10b981", "#34d399", "✔"), C.WARN: ("#f59e0b", "#fbbf24", "!"), C.FAIL: ("#ef4444", "#f87171", "✖")}
LABEL = {C.OK: "سليم", C.WARN: "تنبيه", C.FAIL: "خلل"}


class Ring(QWidget):
    """مقياس دائري لدرجة سلامة النظام."""
    def __init__(self):
        super().__init__(); self.v, self.shown = 0, 0.0; self.setFixedSize(150, 150)
        self.t = QTimer(self); self.t.timeout.connect(self._step); self.t.start(16)

    def set(self, v):
        self.v = v

    def _step(self):
        if abs(self.shown - self.v) > 0.4:
            self.shown += (self.v - self.shown) * 0.12; self.update()

    def paintEvent(self, e):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(14, 14, 122, 122)
        p.setPen(QPen(QColor(99, 102, 241, 40), 12, Qt.SolidLine, Qt.RoundCap)); p.drawArc(r, 0, 360 * 16)
        c = QColor("#10b981" if self.v >= 80 else "#f59e0b" if self.v >= 50 else "#ef4444")
        p.setPen(QPen(c, 12, Qt.SolidLine, Qt.RoundCap)); p.drawArc(r, 90 * 16, int(-360 * 16 * self.shown / 100))
        p.setPen(QColor("#1e1b4b")); p.setFont(QFont("Segoe UI", 26, QFont.Bold)); p.drawText(self.rect().adjusted(0, -8, 0, 0), Qt.AlignCenter, "%d" % round(self.shown))
        p.setPen(QColor("#64748b")); p.setFont(QFont("Segoe UI", 9)); p.drawText(self.rect().adjusted(0, 44, 0, 0), Qt.AlignCenter, "درجة السلامة")
        p.end()


class Card(QFrame):
    def __init__(self, chk, on_fix):
        super().__init__(); self.setObjectName("card"); c1, c2, sym = COL[chk.status]
        h = QHBoxLayout(self); h.setContentsMargins(14, 10, 14, 10)
        b = QLabel(sym); b.setFixedSize(38, 38); b.setAlignment(Qt.AlignCenter)
        b.setStyleSheet("background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 %s,stop:1 %s);color:white;border-radius:12px;font-size:18px;font-weight:700;" % (c1, c2)); h.addWidget(b)
        v = QVBoxLayout(); v.setSpacing(2)
        t = QLabel("<b>%s</b>  <span style='color:%s'>• %s</span>" % (chk.title, c1, LABEL[chk.status])); v.addWidget(t)
        d = QLabel(chk.detail); d.setWordWrap(True); d.setObjectName("hint"); d.setTextInteractionFlags(Qt.TextSelectableByMouse); v.addWidget(d)
        if chk.manual and chk.status != C.OK:
            m = QLabel("➜ " + chk.manual); m.setWordWrap(True); m.setStyleSheet("color:#4338ca;"); m.setTextInteractionFlags(Qt.TextSelectableByMouse); v.addWidget(m)
        h.addLayout(v, 1)
        if chk.fix:
            btn = QPushButton("🛠 " + (chk.fix_label or "إصلاح")); btn.setDefault(True); btn.clicked.connect(lambda: on_fix(chk)); h.addWidget(btn)


class Bridge(QObject):
    done = Signal(object)


class Main(QMainWindow):
    def __init__(self, ctx=None):
        super().__init__(); self.ctx = ctx or C.Ctx(); self.res = []; self.br = Bridge(); self.br.done.connect(self._show)
        self.setWindowTitle("ZK Doctor %s — فحص وصيانة ZK Attendance Pro" % VERSION); self.resize(1000, 720); self.setMinimumSize(820, 560)
        self.bg = AnimatedBackground(theme_name="home"); self.setCentralWidget(self.bg); root = QVBoxLayout(self.bg); root.setContentsMargins(22, 18, 22, 16)
        top = QFrame(); top.setObjectName("card"); th = QHBoxLayout(top); th.setContentsMargins(20, 12, 20, 12)
        ic = QLabel(); ic.setPixmap(theme.badge("shield", "#10b981", "#06b6d4", 64).pixmap(64, 64)); th.addWidget(ic)
        tv = QVBoxLayout(); a = QLabel("ZK Doctor"); a.setObjectName("title"); tv.addWidget(a)
        s = QLabel("يفحص البرنامج والقاعدة والنسخ الاحتياطية والترخيص، ويصلح ما يمكن إصلاحه بأمان — دون حذف أي ملف."); s.setObjectName("hint"); s.setWordWrap(True); tv.addWidget(s)
        self.sum = QLabel("اضغط «فحص الآن»"); self.sum.setStyleSheet("font-weight:700;color:#4338ca;"); tv.addWidget(self.sum); th.addLayout(tv, 1)
        self.ring = Ring(); th.addWidget(self.ring); root.addWidget(top)
        bar = QHBoxLayout()
        self.b_scan = QPushButton("🔍 فحص الآن"); self.b_scan.setDefault(True); self.b_scan.clicked.connect(self.scan)
        self.b_all = QPushButton("🛠 إصلاح كل ما يمكن"); self.b_all.clicked.connect(self.fix_all); self.b_all.setEnabled(False)
        self.b_rep = QPushButton("📄 تصدير تقرير تشخيص"); self.b_rep.clicked.connect(self.report); self.b_rep.setEnabled(False)
        self.b_dir = QPushButton("📂 فتح مجلد البيانات"); self.b_dir.clicked.connect(self.open_dir)
        for b in (self.b_scan, self.b_all, self.b_rep, self.b_dir):
            bar.addWidget(b)
        bar.addStretch()
        self.ip = QLineEdit(); self.ip.setPlaceholderText("عنوان جهاز البصمة  192.168.1.201:4370"); self.ip.setLayoutDirection(Qt.LeftToRight); self.ip.setFixedWidth(250); bar.addWidget(self.ip)
        bt = QPushButton("📡 اختبار جهاز"); bt.clicked.connect(self.test_dev); bar.addWidget(bt); root.addLayout(bar)
        self.sc = QScrollArea(); self.sc.setWidgetResizable(True); self.box = QWidget(); self.lv = QVBoxLayout(self.box); self.lv.setSpacing(8); self.lv.addStretch(); self.sc.setWidget(self.box); root.addWidget(self.sc, 1)
        ft = QLabel("الإصلاحات تنقل الملفات إلى مجلد quarantine ولا تحذفها — يمكن التراجع عنها"); ft.setObjectName("hint"); ft.setAlignment(Qt.AlignCenter); root.addWidget(ft)
        by = QLabel("Osama Zidan - IT & Communication Technology"); by.setObjectName("hint"); by.setAlignment(Qt.AlignCenter); by.setLayoutDirection(Qt.LeftToRight); root.addWidget(by)

    # ---- الفحص
    def scan(self):
        self.b_scan.setEnabled(False); self.sum.setText("جارٍ الفحص…")
        threading.Thread(target=lambda: self.br.done.emit(C.run_all(self.ctx)), daemon=True).start()

    def _show(self, res):
        self.res = res
        while self.lv.count() > 1:
            w = self.lv.takeAt(0).widget()
            if w: w.deleteLater()
        order = {C.FAIL: 0, C.WARN: 1, C.OK: 2}
        for c in sorted(res, key=lambda c: order[c.status]):
            self.lv.insertWidget(self.lv.count() - 1, Card(c, self.fix_one))
        f, w = sum(c.status == C.FAIL for c in res), sum(c.status == C.WARN for c in res)
        self.ring.set(C.score(res)); self.sum.setText("✔ كل شيء سليم" if not f and not w else "%d خلل • %d تنبيه • %d سليم" % (f, w, len(res) - f - w))
        self.b_scan.setEnabled(True); self.b_rep.setEnabled(True); self.b_all.setEnabled(any(c.fix for c in res))

    # ---- الإصلاح
    def fix_one(self, chk, confirm=True):
        if confirm and QMessageBox.question(self, "إصلاح", "%s\n\n%s\n\nمتابعة؟" % (chk.fix_label or chk.title, chk.manual or "لن يُحذف أي ملف.")) != QMessageBox.Yes:
            return None
        ok, msg = C.apply_fix(chk.fix, self.ctx)
        if confirm:
            (QMessageBox.information if ok else QMessageBox.warning)(self, "نتيجة الإصلاح", msg); self.scan()
        return ok, msg

    def fix_all(self):
        todo = [c for c in self.res if c.fix and c.status != C.OK]
        if not todo or QMessageBox.question(self, "إصلاح الكل", "سيتم تنفيذ %d إصلاح (لا حذف، فقط عزل):\n• %s\n\nمتابعة؟" % (len(todo), "\n• ".join(c.fix_label or c.title for c in todo))) != QMessageBox.Yes:
            return
        out = ["%s %s" % ("✅" if ok else "❌", m) for c in todo for ok, m in [self.fix_one(c, False)]]
        QMessageBox.information(self, "نتيجة الإصلاح", "\n".join(out)); self.scan()

    def report(self):
        d = os.path.join(os.path.expanduser("~"), "Documents", "ZKDoctorReports")
        p = C.export_report(self.res, d, self.ctx); QMessageBox.information(self, "تقرير التشخيص", "حُفظ التقرير (بلا أي أسرار) في:\n%s\n\nأرسله للدعم الفني عند الحاجة." % p)

    def open_dir(self):
        try:
            os.makedirs(self.ctx.app_dir, exist_ok=True)
            (os.startfile if sys.platform == "win32" else lambda p: subprocess.Popen(["xdg-open", p]))(self.ctx.app_dir)
        except Exception as e:
            QMessageBox.warning(self, "المجلد", str(e))

    def test_dev(self):
        t = self.ip.text().strip()
        if not t:
            return QMessageBox.information(self, "اختبار جهاز", "اكتب عنوان الجهاز مثل 192.168.1.201:4370")
        host, _, port = t.partition(":")
        try:
            import time; t0 = time.time(); self.ctx.tcp(host, int(port or 4370), 4)
            QMessageBox.information(self, "اختبار جهاز", "✅ الجهاز يستجيب (%d ms). الشبكة سليمة." % ((time.time() - t0) * 1000))
        except (OSError, ValueError) as e:
            QMessageBox.warning(self, "اختبار جهاز", "❌ لا يوجد رد: %s\n\nتحقق من: الكابل/الواي فاي، IP الجهاز (من قائمته COMM)، أن الكمبيوتر والجهاز على نفس الشبكة، وجدار الحماية." % e)


def main():
    from PySide6.QtCore import QTimer as _T
    app = QApplication(sys.argv); app.setStyle("Fusion"); app.setLayoutDirection(Qt.RightToLeft); app.setFont(QFont("Segoe UI", 10)); theme.apply(app)
    w = Main(); w.show(); _T.singleShot(300, w.scan)
    return app.exec()
