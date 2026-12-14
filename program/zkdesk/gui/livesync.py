"""100.32.0 — التحديث بين الأجهزة: أي تعديل من أي جهاز يظهر على باقي الأجهزة خلال ثوانٍ.

كل تعديل بالبرنامج يُكتب بسجل التدقيق (audit) على قاعدة البيانات المشتركة. كل 5 ثوانٍ نسأل قاعدة البيانات سؤالاً
صغيراً واحداً: «هل في سطر جديد بالسجل؟» (بخيط خلفي حتى لا تعلق الواجهة لو الشبكة بطيئة). إذا في سطور من مستخدم
آخر: الصفحة المفتوحة تتحدّث لحالها (إذا ما في نافذة تعديل مفتوحة) ويظهر تنبيه صغير «تحدّثت البيانات من جهاز آخر».
"""
import threading

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QLabel

from ..i18n import T

INTERVAL_MS = 5000
SKIP_PAGES = ("home", "liveboard", "audit")       # صفحات بتتحدث لحالها أو ما بدها إعادة تحميل


class LiveSync(QObject):
    got = Signal(object)

    def __init__(self, win):
        super().__init__(win); self.win, self.last, self.busy = win, None, False
        self.got.connect(self._on_rows)
        self.timer = QTimer(self); self.timer.setInterval(INTERVAL_MS); self.timer.timeout.connect(self.tick); self.timer.start()
        self.toast = QLabel(win); self.toast.setObjectName("synctoast"); self.toast.setProperty("royal_fixed", True); self.toast.hide()
        self.toast.setStyleSheet("QLabel#synctoast{background:#0B1430;color:#FFFFFF;border:1px solid #B8901F;border-radius:14px;padding:10px 16px;"
                                 "font-weight:800;font-size:13px}")
        self.toast.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.hide_t = QTimer(self); self.hide_t.setSingleShot(True); self.hide_t.timeout.connect(self.toast.hide)

    def _db(self):
        try:
            return self.win.repo.db
        except Exception:
            return None

    def tick(self):
        db = self._db()
        if db is None or self.busy or getattr(db, "kind", "") != "mssql":       # نسخة واحدة (SQLite) ما في أجهزة ثانية
            return
        self.busy = True
        last = self.last

        def work():
            rows = None
            try:
                if last is None:
                    r = db.one("SELECT MAX(id) AS m FROM audit"); rows = ("init", int((r or {}).get("m") or 0))
                else:
                    got = db.q("SELECT id, usr, what FROM audit WHERE id>? ORDER BY id", (last,))
                    rows = ("rows", [dict(x) for x in (got or [])][:200])
            except Exception:
                rows = None
            self.got.emit(rows)
        threading.Thread(target=work, daemon=True).start()

    def _on_rows(self, res):
        self.busy = False
        if not res:
            return
        kind, data = res
        if kind == "init":
            self.last = data; return
        if not data:
            return
        self.last = max(int(x["id"]) for x in data)
        me = str((getattr(self.win, "user", None) or {}).get("username") or "")
        other = [x for x in data if str(x.get("usr") or "") != me]
        if not other:
            return
        self.refresh_current()
        x = other[-1]
        self.show_toast("🔄  " + T("تحدّثت البيانات من جهاز آخر") + " — %s: %s" % (x.get("usr") or "", str(x.get("what") or "")[:70]))

    def refresh_current(self):
        w = self.win
        key = getattr(w, "cur", None)
        if not key or key in SKIP_PAGES or QApplication.activeModalWidget() is not None:
            return
        pg = (getattr(w, "pages", {}) or {}).get(key)
        fn = getattr(pg, "refresh", None)
        if callable(fn):
            try:
                fn()
            except Exception:
                pass

    def show_toast(self, text):
        t = self.toast; t.setText(text); t.adjustSize()
        w = self.win; t.move(24 if w.layoutDirection() == Qt.RightToLeft else w.width() - t.width() - 24, w.height() - t.height() - 46)
        t.show(); t.raise_(); self.hide_t.start(6000)
