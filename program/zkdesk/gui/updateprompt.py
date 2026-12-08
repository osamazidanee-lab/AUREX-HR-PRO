"""نافذة «يوجد تحديث جديد» وسط البرنامج عند التشغيل: تحديث الآن أو لاحقاً."""
import threading
from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QVBoxLayout

from .. import backup, selfupdate
from ..i18n import T
from . import pages, theme


class UpdatePrompt(QDialog):
    def __init__(self, parent, repo, info, version):
        super().__init__(parent)
        self.repo, self.info, self.busy, self.done_bytes = repo, info, False, (0, 0)
        self.setWindowTitle(T("تحديث البرنامج")); self.setModal(True); self.setFixedWidth(460)
        v = QVBoxLayout(self); v.setContentsMargins(24, 20, 24, 18); v.setSpacing(10)
        icon = QLabel(); icon.setPixmap(theme.lux("download", 64).pixmap(64, 64)); icon.setAlignment(Qt.AlignCenter); v.addWidget(icon)
        title = QLabel(T("يوجد تحديث جديد للبرنامج")); title.setAlignment(Qt.AlignCenter); title.setStyleSheet("font-size:19px;font-weight:900"); v.addWidget(title)
        ver = QLabel("%s <b>%s</b> &nbsp;•&nbsp; %s <b style='color:%s'>%s</b>" % (T("نسختك"), version, T("الجديدة"), theme.ink("#2563EB"), info.get("version", "")))
        ver.setAlignment(Qt.AlignCenter); v.addWidget(ver)
        notes = (info.get("notes") or "").strip()
        if notes:
            box = QFrame(); box.setObjectName("card"); bv = QVBoxLayout(box)
            n = QLabel(notes[:400]); n.setTextFormat(Qt.PlainText); n.setWordWrap(True); bv.addWidget(n); v.addWidget(box)
        self.status = QLabel(T("تُؤخذ نسخة احتياطية تلقائياً قبل التحديث، وبياناتك تبقى كما هي.")); self.status.setObjectName("hint")
        self.status.setWordWrap(True); self.status.setAlignment(Qt.AlignCenter); v.addWidget(self.status)
        self.bar = QProgressBar(); self.bar.setRange(0, 0); self.bar.setFixedHeight(12); self.bar.setTextVisible(False); self.bar.hide(); v.addWidget(self.bar)
        row = QHBoxLayout()
        self.now = QPushButton(T("تحديث البرنامج الآن")); self.now.setObjectName("primary"); self.now.setMinimumHeight(40); self.now.clicked.connect(self.start)
        self.later = QPushButton(T("تحديث لاحقاً")); self.later.setMinimumHeight(40); self.later.clicked.connect(self.reject)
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
        self._set_busy(True); self.status.setText(T("جارٍ تنزيل التحديث..."))
        pages.run_bg(self, lambda: selfupdate.download(self.info, lambda d, t: setattr(self, "done_bytes", (d, t))), self._downloaded)

    def _downloaded(self, path, err):
        if err:
            self._set_busy(False); self.status.setText(T("تعذّر التحديث: ") + str(err)[:200]); return
        self.status.setText(T("اكتمل التنزيل. يُغلق البرنامج الآن ويُثبَّت التحديث..."))
        selfupdate.install_and_restart(path)


def check_on_start(win, repo, version):
    """يفحص بصمت في الخلفية (دون مؤشر انتظار)، ويعرض النافذة فقط إن وُجدت نسخة أحدث. بلا إنترنت لا يظهر شيء."""
    found = []
    t = threading.Thread(target=lambda: found.append(selfupdate.check(version)), daemon=True); t.start()
    timer = QTimer(win)

    def poll():
        if t.is_alive():
            return
        if getattr(win, "_locked", False):         # الشاشة مقفلة: ننتظر فتحها
            return
        timer.stop()
        if found and found[0]:
            UpdatePrompt(win, repo, found[0], version).exec()
    timer.timeout.connect(poll); timer.start(500)
