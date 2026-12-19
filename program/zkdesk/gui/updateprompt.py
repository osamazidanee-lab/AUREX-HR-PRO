"""نافذة «يوجد تحديث جديد» وسط البرنامج عند التشغيل: تحديث الآن أو لاحقاً."""
import html, re, threading
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from .. import backup, selfupdate
from ..i18n import T
from . import pages, theme


def plain(text, limit=300):
    """100.30.1: نص من خارج التوقيع (ملاحظات التحديث في جدول net_update المشترك، أو latest.json) يُعرض نصاً
    صريحاً فقط — لا HTML ولا روابط ولا صور: يُزال كل محرف تحكّم ويُهرَّب كل وسم."""
    t = re.sub(r"[\x00-\x08\x0b-\x1f\x7f\u202a-\u202e\u2066-\u2069]", "", str(text or ""))[:limit]
    return html.escape(t, quote=True)


class UpdatePrompt(QDialog):
    """نافذة التحديث — تصميم 10.11.0: بطاقة زجاجية فاتحة بوسط الشاشة، أيقونة تنزيل متدرّجة، نسختك ← الجديدة،
    قائمة «الجديد في هذا الإصدار»، ثلاث بطاقات طمأنة، وزر تحديث متدرّج."""
    def __init__(self, parent, repo, info, version):
        super().__init__(parent)
        self.repo, self.info, self.busy, self.done_bytes = repo, info, False, (0, 0)
        self.setWindowTitle(T("تحديث البرنامج")); self.setModal(True); self.setFixedWidth(540)
        self.setStyleSheet("QDialog{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #FFFFFF,stop:1 #EEF2FF)}QLabel{background:transparent}"
                           "QPushButton#upnow{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #2563EB,stop:1 #7C3AED);color:#fff;border:none;border-radius:14px;font-size:15px;font-weight:900}"
                           "QPushButton#upnow:disabled{background:#94A3B8}"
                           "QPushButton#uplater{background:#fff;color:#1E293B;border:1px solid #CBD5E1;border-radius:14px;font-size:14px;font-weight:800}"
                           "QProgressBar{background:#E5ECFB;border:none;border-radius:6px}QProgressBar::chunk{border-radius:6px;background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #2563EB,stop:1 #7C3AED)}")
        v = QVBoxLayout(self); v.setContentsMargins(28, 24, 28, 22); v.setSpacing(12)
        icon = QLabel(); icon.setPixmap(theme.lux("download", 76, ("#3B82F6", "#7C3AED")).pixmap(76, 76)); icon.setAlignment(Qt.AlignCenter); v.addWidget(icon)
        title = QLabel(T("يوجد تحديث جديد للبرنامج")); title.setAlignment(Qt.AlignCenter); title.setStyleSheet("font-size:22px;font-weight:900;color:#0B1B3F"); v.addWidget(title)
        vr = QHBoxLayout(); vr.addStretch()
        mine = QLabel("%s <b>%s</b>" % (T("نسختك"), plain(__import__("zkdesk.verinfo", fromlist=["display"]).display(version), 40))); mine.setStyleSheet("background:#F1F5F9;color:#334155;border-radius:11px;padding:3px 12px")
        arrow = QLabel("←"); arrow.setStyleSheet("color:#2563EB;font-size:16px;font-weight:900")
        new = QLabel("%s <b>%s</b>" % (T("الجديدة"), plain(__import__("zkdesk.verinfo", fromlist=["display"]).display(info.get("version", "")), 40))); new.setStyleSheet("background:#2563EB;color:#fff;border-radius:11px;padding:3px 12px")
        for w in (mine, arrow, new):
            vr.addWidget(w)
        vr.addStretch(); v.addLayout(vr)
        notes = (info.get("notes") or "").strip()
        if notes:
            box = QFrame(); box.setObjectName("upnotes"); box.setStyleSheet("QFrame#upnotes{background:#fff;border:1px solid #E0E7FF;border-radius:16px}")
            bv = QVBoxLayout(box); bv.setContentsMargins(16, 12, 16, 12); bv.setSpacing(4)
            h = QLabel(T("الجديد في هذا الإصدار")); h.setStyleSheet("color:#1E3A8A;font-weight:900"); bv.addWidget(h)
            body = notes.split(":", 1)[-1] if notes.startswith("إصدار") else notes
            items = [x.strip(" .؛") for x in body.replace("؛", "،").split("،") if x.strip()][:6]
            for it in items:                       # 100.30.1: الملاحظات غير موقّعة — نص صريح مُهرَّب، والوسم الوحيد هو النقطة
                l = QLabel("<span style='color:#2563EB'>●</span>&nbsp; %s" % plain(it)); l.setTextFormat(Qt.RichText)
                l.setOpenExternalLinks(False); l.setTextInteractionFlags(Qt.NoTextInteraction)
                l.setWordWrap(True); l.setStyleSheet("font-size:12.5px;color:#1E293B"); bv.addWidget(l)
                l.setObjectName("upnote")
            v.addWidget(box)
        cards = QHBoxLayout(); cards.setSpacing(8)
        for txt, fg, bg in (("نسخة احتياطية تلقائية قبل التحديث", "#047857", "#ECFDF5"), ("بياناتك وإعداداتك تبقى كما هي", "#1D4ED8", "#EFF6FF"),
                            (("الحجم %.0f ميغا تقريباً" % (float(info.get("size") or 0) / 1048576)) if info.get("size") else "دقيقة تقريباً", "#6D28D9", "#F5F3FF")):
            c = QLabel(T(txt)); c.setWordWrap(True); c.setAlignment(Qt.AlignCenter); c.setMinimumHeight(46)
            c.setStyleSheet("background:%s;color:%s;border-radius:12px;padding:6px;font-weight:800;font-size:11.5px" % (bg, fg)); cards.addWidget(c, 1)
        v.addLayout(cards)
        self.status = QLabel(""); self.status.setObjectName("hint"); self.status.setWordWrap(True); self.status.setAlignment(Qt.AlignCenter); self.status.hide(); v.addWidget(self.status)
        self.bar = QProgressBar(); self.bar.setRange(0, 0); self.bar.setFixedHeight(12); self.bar.setTextVisible(False); self.bar.hide(); v.addWidget(self.bar)
        row = QHBoxLayout(); row.setSpacing(10)
        self.now = QPushButton(T("تحديث البرنامج الآن")); self.now.setObjectName("upnow"); self.now.setMinimumHeight(48); self.now.clicked.connect(self.start)
        self.later = QPushButton(T("لاحقاً")); self.later.setObjectName("uplater"); self.later.setMinimumHeight(48); self.later.clicked.connect(self.reject)
        row.addWidget(self.now, 2); row.addWidget(self.later, 1); v.addLayout(row)
        self.timer = QTimer(self); self.timer.timeout.connect(self._progress)

    def reject(self):
        if not self.busy:                 # لا تُغلق أثناء التنزيل
            super().reject()

    def _set_busy(self, on):
        self.busy = on; self.now.setEnabled(not on); self.later.setEnabled(not on); self.bar.setVisible(on)
        if on:
            self.timer.start(200)
        else:
            self.timer.stop()

    def _progress(self):
        done, total = self.done_bytes
        if total:
            self.bar.setRange(0, 100); self.bar.setValue(int(done * 100 / total)); self.status.setText("%s %d%%" % (T("جارٍ تنزيل التحديث"), done * 100 / total))

    def start(self):
        try:
            saved = backup.auto_backup(self.repo)
        except Exception:
            saved = None
        if not saved and not pages.ask(self, "تعذّر أخذ نسخة احتياطية تلقائية. هل تريد المتابعة بالتحديث دون نسخة؟"):
            return
        self._set_busy(True); self.status.show(); self.status.setText(T("جارٍ تنزيل التحديث…"))
        pages.run_bg(self, lambda: selfupdate.download(self.info, lambda d, t: setattr(self, "done_bytes", (d, t))), self._downloaded)

    def _downloaded(self, path, err):
        if err:
            self._set_busy(False); self.status.show(); self.status.setText(T("تعذّر التحديث: ") + str(err)[:200]); return
        self.status.setText(T("اكتمل التنزيل. يُغلق البرنامج الآن ويُثبَّت التحديث…"))
        try:
            selfupdate.install_and_restart(path)
        except selfupdate.UpdateError as e:                  # 100.29.2: الملف تغيّر بعد التحقق
            self._set_busy(False); self.status.setText(T("تعذّر التحديث: ") + str(e)[:200])


RECHECK_HOURS = 6          # 101.1.0: البرنامج المفتوح لأيام (وضع الخلفية) بيفحص كمان كل 6 ساعات، مش بس عند الفتح


def check_on_start(win, repo, version, every_hours=RECHECK_HOURS):
    """يفحص بصمت في الخلفية (دون مؤشر انتظار)، ويعرض النافذة فقط إن وُجدت نسخة أحدث. بلا إنترنت لا يظهر شيء.
    101.1.0: لكل المستخدمين (قبل كان لمن عنده صلاحية النسخ الاحتياطي بس، فالمستخدم العادي ما كان يوصله تحديث أبداً)،
    ويعيد الفحص كل every_hours ساعة؛ نفس النسخة ما بتنعرض أكثر من مرة كل every_hours ساعة لو ضغط «لاحقاً»."""
    import time as _t
    state = {"shown": {}, "busy": False}

    def once():
        if state["busy"]:
            return
        state["busy"] = True
        found = []
        t = threading.Thread(target=lambda: found.append(selfupdate.check(version)), daemon=True); t.start()
        timer = QTimer(win)

        def poll():
            if t.is_alive():
                return
            if getattr(win, "_locked", False) or getattr(win, "_upd_open", False):     # الشاشة مقفلة أو نافذة تحديث مفتوحة
                return
            timer.stop(); state["busy"] = False
            info = found[0] if found else None
            if not info:
                return
            v = str(info.get("version") or "")
            last = state["shown"].get(v, 0)
            if last and _t.time() - last < every_hours * 3600 - 60:
                return
            state["shown"][v] = _t.time(); win._upd_open = True
            try:
                UpdatePrompt(win, repo, info, version).exec()
            finally:
                win._upd_open = False
        timer.timeout.connect(poll); timer.start(500)

    once()
    if every_hours and every_hours > 0:
        again = QTimer(win); again.timeout.connect(once); again.start(int(every_hours * 3600 * 1000))
        win._upd_recheck = again
    return state


class NetUpdatePrompt(UpdatePrompt):
    """تحديث جهاز فرعي من الجهاز الرئيسي عبر الشبكة (100.10.1): المثبّت محفوظ في القاعدة المشتركة، فلا يحتاج
    الفرعي إنترنت. «إلزامي» = لا يوجد زر «لاحقاً» ويبدأ التحديث تلقائياً بعد عدّ تنازلي."""
    COUNT = 30

    def __init__(self, parent, repo, info, version):
        super().__init__(parent, repo, dict(info), version)
        self.setWindowTitle(T("تحديث من الجهاز الرئيسي"))
        # 100.29.2 (أمان): «إلزامي» يبدأ تلقائياً فقط إن كان التحديث موقّعاً بمفتاح التحديثات (أي جهاز يملك حساب SQL
        # يستطيع كتابة جدول التحديث؛ غير الموقّع يحتاج ضغطة المستخدم نفسه).
        # 100.30.1: «forced» و notes خارج التوقيع (AUREXUPD1|version|url|sha256) — فالإلزامي يبدأ تلقائياً فقط إن كانت
        # النسخة الموقّعة أحدث فعلاً من النسخة الشغّالة، والتنزيل نفسه يرفض أي نسخة ليست أحدث (لا تخفيض بتبديل الصف).
        self.my_version = version
        self.forced = bool(info.get("forced")) and bool(info.get("signed")) and selfupdate.is_newer(str(info.get("version") or ""), str(version or ""))
        self.status.show(); self.status.setText(T("النسخة الجديدة منشورة على الجهاز الرئيسي، التنزيل من الشبكة الداخلية بدون إنترنت."))
        if not info.get("signed"):
            self.status.setText(T("تنبيه: هذا التحديث غير موقّع بمفتاح البرنامج (نُشر من ملف يدوياً)، ثبّته فقط إن كنت متأكداً أن الجهاز الرئيسي نشره."))
        if self.forced:
            self.later.hide(); self.left = self.COUNT
            self.cd = QTimer(self); self.cd.timeout.connect(self._tick); self.cd.start(1000); self._tick()

    def _tick(self):
        if self.busy:
            return self.cd.stop()
        self.now.setText("%s (%d)" % (T("تحديث إلزامي: يبدأ تلقائياً"), self.left)); self.left -= 1
        if self.left < 0:
            self.cd.stop(); self.start()

    def reject(self):
        if not self.forced:
            super().reject()

    def start(self):
        from .. import netsys
        try:
            backup.auto_backup(self.repo)
        except Exception:
            pass
        self._set_busy(True); self.status.setText(T("جارٍ أخذ التحديث من الجهاز الرئيسي…"))
        pages.run_bg(self, lambda: netsys.fetch_update(self.repo.db, newer_than=self.my_version), self._downloaded)
