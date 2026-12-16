"""100.32.0 — التحديث بين الأجهزة: أي تعديل من أي جهاز يظهر على باقي الأجهزة خلال ثوانٍ.

كل تعديل بالبرنامج يُكتب بسجل التدقيق (audit) على قاعدة البيانات المشتركة. كل 5 ثوانٍ نسأل قاعدة البيانات سؤالاً
صغيراً واحداً: «هل في سطر جديد بالسجل؟» (بخيط خلفي حتى لا تعلق الواجهة لو الشبكة بطيئة). إذا في سطور من مستخدم
آخر: الصفحة المفتوحة تتحدّث لحالها (إذا ما في نافذة تعديل مفتوحة) ويظهر تنبيه صغير «تحدّثت البيانات من جهاز آخر».
"""
import threading
import time

from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtWidgets import QApplication, QLabel

from ..i18n import T

INTERVAL_MS = 5000
SKIP_PAGES = ("home", "liveboard", "audit", "changes")       # صفحات بتتحدث لحالها أو ما بدها إعادة تحميل

# 100.39.1: الساعة 8 الصبح كل بصمة جوال بتكتب سطر تدقيق باسم «mobile»، وكانت كل الأجهزة التانية تعيد تحميل صفحتها
# المفتوحة (الرواتب مثلاً) كل 5 ثواني — مئات الطلبات بالدقيقة لكل جهاز. هلق:
#  • سطور بصمات الجوال (وموقعها وتنبيهاتها) ما بتحدّث إلا الصفحات اللي بتعرض البصمات نفسها.
#  • سطور ما بتغيّر أي بيانات معروضة (دخول/خروج لوحة المدير...) ما بتحدّث ولا صفحة.
#  • الصفحات التقيلة (الرواتب والتقارير...) بتتحدّث مرة كل 30 ثانية بالأكثر؛ التغيير اللي بيوصل بالنص بيتأجّل لآخر المدة.
CHECKIN_MARKS = ("تسجيل بصمة", "موقع بصمة", "تنبيه موقع", "رفض بصمة", "Fake GPS", "الاستراحة")
NOISE_MARKS = ("دخول لوحة المدير", "خروج من لوحة المدير")
PUNCH_PAGES = ("attsearch", "reports", "tamper", "overtime", "discipline")   # صفحات بتعرض بصمات اليوم نفسها
HEAVY_PAGES = ("payroll", "ledger", "paycost", "payclose", "raises", "reports", "charts", "predict", "followup", "eos",
               "attsearch", "overtime", "discipline", "tamper", "roster")
HEAVY_MIN_SEC = 30


def row_matters(row, page):
    """هل سطر التدقيق هاد ممكن يغيّر اللي معروض بالصفحة page؟"""
    usr, what = str(row.get("usr") or ""), str(row.get("what") or "")
    # 100.41.0: سطور الجوال صارت باسم فاعلها الحقيقي («موظف: 100»، «جوال · ...») بدل «mobile»
    if usr != "mobile" and not usr.startswith(("موظف:", "جوال")):
        return True
    if any(m in what for m in NOISE_MARKS):
        return False
    if any(m in what for m in CHECKIN_MARKS):
        return page in PUNCH_PAGES
    return True


class LiveSync(QObject):
    got = Signal(object)

    def __init__(self, win):
        super().__init__(win); self.win, self.last, self.busy = win, None, False
        self._done_at = {}                     # الصفحة -> آخر تحديث تلقائي (monotonic)
        self.pend = QTimer(self); self.pend.setSingleShot(True); self.pend.timeout.connect(self.request_refresh)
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
        key = getattr(self.win, "cur", None)
        other = [x for x in data if str(x.get("usr") or "") != me and row_matters(x, key)]
        if not other:
            return
        self.request_refresh()
        x = other[-1]
        self.show_toast("🔄  " + T("تحدّثت البيانات من جهاز آخر") + " — %s: %s" % (x.get("usr") or "", str(x.get("what") or "")[:70]))

    def request_refresh(self):
        """تحديث الصفحة المفتوحة الآن، أو (صفحة تقيلة اتحدّثت قبل أقل من 30 ثانية) مرة وحدة بآخر المدة."""
        key = getattr(self.win, "cur", None)
        if not key or key in SKIP_PAGES:
            return
        if key in HEAVY_PAGES:
            left = HEAVY_MIN_SEC - (time.monotonic() - self._done_at.get(key, -1e9))
            if left > 0:
                if not self.pend.isActive():
                    self.pend.start(int(left * 1000) + 50)
                return
        self.refresh_current()

    def refresh_current(self):
        w = self.win
        key = getattr(w, "cur", None)
        if not key or key in SKIP_PAGES or QApplication.activeModalWidget() is not None:
            return
        self._done_at[key] = time.monotonic()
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
