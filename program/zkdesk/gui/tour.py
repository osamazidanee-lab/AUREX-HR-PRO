"""101.0.0: جولة تعريفية قصيرة أول مرة يفتح فيها المستخدم الإصدار 5.0 (5 خطوات، تنعرض مرة وحدة لكل مستخدم)."""
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from ..i18n import T

STEPS = [
    ("home", "أهلاً بك في AUREX HR PRO 5.0",
     "هذه جولة سريعة من خمس خطوات تعرّفك على مكان كل شيء في البرنامج. يمكنك تخطيها في أي وقت، وتجدها لاحقاً في «النظام ‹ المساعدة والدعم ‹ دليل الاستخدام» بزر «جولة تعريفية»."),
    ("menu", "القوائم في الأعلى",
     "الشريط الكحلي في الأعلى فيه أقسام البرنامج: الموظفون، الحضور، الرواتب، الأجهزة، النظام، الإعدادات. اضغط أي قسم لتظهر صفحاته. إعدادات الحضور والرواتب والأجهزة في آخر قائمة كل منها، و«الإعدادات» لإعدادات البرنامج العامة."),
    ("search", "البحث",
     "زر البحث (العدسة) في الشريط العلوي، أو الاختصار Ctrl+K، يفتح نافذة بحث تصل بها إلى أي صفحة أو موظف بكتابة جزء من الاسم. ومربعات البحث داخل الصفحات تحمل أيقونة العدسة."),
    ("back", "زر الرجوع والشريط الجانبي",
     "زر «رجوع» أعلى كل صفحة يعيدك للصفحة السابقة، والسهم الصغير بجانبه يعرض آخر الصفحات التي فتحتها. والشريط الجانبي في الرئيسية يفتح الصفحات الأكثر استخداماً بضغطة."),
    ("door", "الأبواب والتحكم بالدخول",
     "صفحة جديدة في «الأجهزة ‹ الأبواب والتحكم بالدخول»: حالة كل باب، وزر فتح الباب مباشرة، وسجل الدخول. ويمكن فتح الأبواب أيضاً من تطبيق المدير على الآيفون، وتصل إلى تطبيق الأندرويد مع تحديثه القادم."),
]


def key_for(user):
    return "tour_done_5_%s" % (user or "")


def should_show(repo, user):
    try:
        return repo.setting(key_for(user), "") != "1"
    except Exception:
        return False


class TourDialog(QDialog):
    def __init__(self, parent, repo=None, user=""):
        super().__init__(parent)
        self.repo, self.user, self.i = repo, user, 0
        self.setWindowTitle(T("جولة تعريفية")); self.setModal(True); self.setMinimumWidth(520)
        self.setObjectName("tourDialog")
        self.setStyleSheet("#tourDialog{background:#FFFFFF}"
                           "QLabel#tourTitle{font-size:19px;font-weight:900;color:#0B1430}"
                           "QLabel#tourText{font-size:14px;color:#334155;line-height:160%}"
                           "QLabel#tourIcon{background:#0B1430;border-radius:16px}")
        v = QVBoxLayout(self); v.setContentsMargins(26, 22, 26, 18); v.setSpacing(12)
        top = QHBoxLayout(); top.setSpacing(14)
        self.icon = QLabel(); self.icon.setObjectName("tourIcon"); self.icon.setFixedSize(56, 56); self.icon.setAlignment(Qt.AlignCenter)
        top.addWidget(self.icon)
        col = QVBoxLayout(); col.setSpacing(2)
        self.step = QLabel(); self.step.setStyleSheet("color:#8A6A12;font-weight:800;font-size:12px")
        self.title = QLabel(); self.title.setObjectName("tourTitle"); self.title.setWordWrap(True)
        col.addWidget(self.step); col.addWidget(self.title); top.addLayout(col, 1)
        v.addLayout(top)
        self.text = QLabel(); self.text.setObjectName("tourText"); self.text.setWordWrap(True); self.text.setMinimumHeight(80)
        v.addWidget(self.text)
        self.dots = QHBoxLayout(); self.dots.setSpacing(6); self.dot_w = []
        dw = QWidget(); dw.setLayout(self.dots)
        for _ in STEPS:
            d = QLabel(); d.setFixedSize(10, 10); self.dots.addWidget(d); self.dot_w.append(d)
        self.dots.addStretch(1)
        b = QHBoxLayout(); b.addWidget(dw, 1)
        self.skip = QPushButton(T("تخطّي الجولة")); self.prev = QPushButton(T("السابق")); self.next = QPushButton(T("التالي"))
        self.next.setDefault(True)
        self.next.setStyleSheet("QPushButton{background:#0B1430;color:#FFFFFF;border-radius:10px;padding:7px 22px;font-weight:800}")
        for x in (self.skip, self.prev, self.next):
            x.setCursor(Qt.PointingHandCursor); b.addWidget(x)
        v.addLayout(b)
        self.skip.clicked.connect(self.finish); self.prev.clicked.connect(lambda: self.go(-1)); self.next.clicked.connect(lambda: self.go(1))
        self.show_step()

    def show_step(self):
        ic, t, s = STEPS[self.i]
        try:
            from .design2 import pix
            self.icon.setPixmap(pix({"menu": "grid", "back": "left"}.get(ic, ic), 28, "#D9B14F", 2.0))
        except Exception:
            pass
        self.step.setText(T("الخطوة %d من %d") % (self.i + 1, len(STEPS)))
        self.title.setText(T(t)); self.text.setText(T(s))
        for j, d in enumerate(self.dot_w):
            d.setStyleSheet("background:%s;border-radius:5px" % ("#D9B14F" if j == self.i else "#E2E8F0"))
        self.prev.setEnabled(self.i > 0)
        self.next.setText(T("إنهاء") if self.i == len(STEPS) - 1 else T("التالي"))

    def go(self, d):
        if self.i + d >= len(STEPS):
            return self.finish()
        self.i = max(0, self.i + d); self.show_step()

    def finish(self):
        if self.repo is not None:
            try:
                self.repo.set_setting(key_for(self.user), "1")
            except Exception:
                pass
        self.accept()


def maybe_show(win, repo, user):
    if should_show(repo, user):
        TourDialog(win, repo, user).exec()
