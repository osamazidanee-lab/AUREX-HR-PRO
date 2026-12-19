# -*- coding: utf-8 -*-
"""101.1.0 — واجهة «بموافقة المدير» على الكمبيوتر.

* جهة صاحب الطلب: needs() بتقول إذا العملية لازم تروح طلب، وsubmit() بتطلب السبب (إذا مش موجود) وبتسجّل الطلب
  وبتعرض البطاقة الصفراء «بانتظار موافقة المدير». القيمة القديمة بتضل لحد ما المدير يقرّر.
* جهة المدير («الشكل 2»): بطاقة بالزاوية فوق تحت الجرس، رأس أحمر/برتقالي بيرمش «بانتظار قرارك الآن»، القديم مشطوب
  والجديد أخضر كبير، والطلبات التانية مكدّسة وراها. موافقة / رفض (بسبب اختياري) / لاحقاً (10 دقائق، ساعة، نهاية الدوام،
  غداً صباحاً). الجرس بيضوي بالعدد، صوت قصير مع كل طلب جديد، تذكير بعد 10 دقائق ثم كل ساعة، ووميض بشريط المهام لو
  البرنامج مصغّر.
* صفحة «طلبات الموافقة»: المعلّقة (مع موافقة على المحدد) وآخر القرارات.

النافذة الرئيسية بتسجّل حالها على repo.apr_win (فيها user وgranted الحاليين) — هيك أي نافذة حوار بتعرف المستخدم
وصلاحياته بلا ما نمرّرهم بكل مكان. بلا نافذة (اختبارات قديمة، أدوات) = كل شي مباشر زي قبل."""
import threading
import time
from datetime import datetime

from PySide6.QtCore import QEasingCurve, QObject, QPoint, QPropertyAnimation, QRect, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QDialog, QFrame, QGraphicsDropShadowEffect, QHBoxLayout,
                               QLabel, QMenu, QPlainTextEdit, QPushButton, QTableWidgetItem, QVBoxLayout, QWidget)

from .. import approvals, perms
from ..i18n import T

POLL_MS = 30000                     # فحص الطلبات كل 30 ثانية
FIRST_REMIND = 10 * 60              # أول تذكير بعد 10 دقائق
REPEAT_REMIND = 60 * 60             # وبعدها كل ساعة
TOAST_MS = 6000                     # إشعار الموافقة الأخضر بيختفي لحاله بعد 6 ثواني
CARD_W = 420
RED, ORANGE, GREEN, AMBER, INK, MUTED = "#E11D48", "#F97316", "#16A34A", "#F59E0B", "#0F1B2D", "#5B6B82"


# ---------------------------------------------------------------- الجلسة والقرار «مباشر أو طلب»
def session(repo):
    """(المستخدم، الصلاحيات) للجلسة الحالية، أو (None, None) بلا نافذة رئيسية."""
    w = getattr(repo, "apr_win", None)
    if w is None:
        return None, None
    try:
        return getattr(w, "user", None), getattr(w, "granted", None)
    except RuntimeError:                                   # النافذة انحذفت
        return None, None


def _field_key(col):
    from .. import fieldperms as FP
    return FP.EDIT_COLS.get(col) or FP.COL.get(col) or col


def needs(repo, op, cols=()):
    """True = العملية (أو أحد الأعمدة المعدّلة) بتنحفظ كطلب لحد ما يوافق المدير."""
    user, g = session(repo)
    if user is None or g is None or "*" in g or perms.is_admin_user(user):
        return False
    if perms.needs_approval(g, op):
        return True
    nfa = getattr(perms, "needs_field_approval", lambda _g, _k: False)
    try:
        return any(nfa(g, _field_key(c)) for c in cols)
    except Exception:
        return False


def ask_reason(parent, title, summary=""):
    """نافذة السبب الإجباري. ترجع النص أو None لو انلغت. (الاختبارات بتبدّلها.)"""
    d = ReasonDialog(parent, title, summary)
    return d.text() if d.exec() == QDialog.Accepted else None


def ask_reject_reason(parent):
    """سبب الرفض (اختياري). ترجع النص (ممكن فاضي) أو None لو رجع."""
    d = RejectDialog(parent)
    return d.text() if d.exec() == QDialog.Accepted else None


def submit(owner, repo, op, emp_id=0, title="", old_txt="", new_txt="", payload=None, reason=None):
    """يسجّل طلب موافقة (بيسأل عن السبب إذا ما انبعت). يرجع رقم الطلب، أو 0 لو المستخدم لغى أو صار خطأ."""
    from . import pages as P
    user, _g = session(repo)
    if reason is None or not str(reason).strip():
        reason = ask_reason(owner, title or approvals.OPS.get(op, op), _summary(old_txt, new_txt))
        if reason is None:
            return 0
    try:
        rid = approvals.submit(repo, user, op, emp_id, title, old_txt, new_txt, reason, payload)
    except ValueError as ex:
        P.say(owner, str(ex), True); return 0
    c = getattr(getattr(repo, "apr_win", None), "apr", None)
    if c is not None:
        c.submitted(rid)
    else:
        P.say(owner, "أُرسل الطلب إلى المدير، ولن يُحفظ التعديل قبل موافقته.")
    return rid


def _summary(old_txt, new_txt):
    o, n = str(old_txt or "").strip(), str(new_txt or "").strip()
    if o and n:
        return "\u2066%s\u2069  %s  \u2066%s\u2069" % (o, _arrow(), n)
    return n or o


# ---------------------------------------------------------------- أوقات التذكير
def _ts(s):
    try:
        return datetime.strptime(str(s)[:19], "%Y-%m-%d %H:%M:%S").timestamp()
    except (ValueError, TypeError):
        return time.time()


def age_min(req, now=None):
    return max(0, int(((now or time.time()) - _ts(req.get("created"))) // 60))


def age_text(req, now=None, waiting=False):
    m = age_min(req, now)
    if m < 1:
        return T("الآن")
    if m < 60:
        return (T("ينتظر منذ %d د") if waiting else T("منذ %d د")) % m
    return (T("ينتظر منذ %d س") if waiting else T("منذ %d س")) % (m // 60)


def remind_due(created, last, now):
    """هل لازم نرجّع نعرض الطلب هلق؟ أول تذكير بعد 10 دقائق من وصوله، وبعدها كل ساعة من آخر عرض."""
    if now - created < FIRST_REMIND:
        return False
    if last < created + FIRST_REMIND:
        return True
    return now - last >= REPEAT_REMIND


def snooze_choices(repo=None, now=None):
    """[(النص، وقت الرجوع datetime)] لقائمة «لاحقاً»."""
    from datetime import timedelta
    n = now or datetime.now()
    hour = 17
    try:
        sh = next((s for s in (repo.shifts() if repo is not None else []) if s.get("active", 1)), None)
        if sh and sh.get("end_t"):
            hour = int(str(sh["end_t"]).split(":")[0])
    except Exception:
        pass
    return [(T("بعد 10 دقائق"), n + timedelta(minutes=10)), (T("بعد ساعة"), n + timedelta(hours=1)),
            (T("نهاية الدوام"), approvals.end_of_shift(n, hour)), (T("غداً صباحاً"), approvals.tomorrow_morning(n))]


def _esc(s):
    return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _what(req):
    """«تعديل وقت بصمة: أحمد خالد» — اسم العملية مترجم، والباقي (اسم الموظف) كما هو."""
    lab, t = str(req.get("op_label") or ""), str(req.get("title") or "")
    if lab and t.startswith(lab):
        return T(lab) + t[len(lab):]
    return t or T(lab)


def _arrow():
    return "←" if QApplication.isRightToLeft() else "→"


def _shadow(w, color=QColor(11, 31, 58, 90), blur=34, dy=6):
    e = QGraphicsDropShadowEffect(w); e.setBlurRadius(blur); e.setOffset(0, dy); e.setColor(color); w.setGraphicsEffect(e)


def _button(text, kind):
    b = QPushButton(text); b.setCursor(Qt.PointingHandCursor); b.setMinimumHeight(40); b.setProperty("royal_fixed", True)
    st = {"ok": "background:%s;color:#FFFFFF;border:none" % GREEN,
          "no": "background:#FFFFFF;color:%s;border:1.5px solid %s" % (RED, RED),
          "": "background:#F1F5F9;color:%s;border:1px solid #D5DCE6" % INK,
          "amber": "background:#FFFFFF;color:#B45309;border:1px solid #FCD34D"}[kind]
    b.setStyleSheet("QPushButton{%s;border-radius:10px;padding:4px 16px;font-weight:800;font-size:14px}"
                    "QPushButton:hover{border-width:2px}" % st)
    return b


# ---------------------------------------------------------------- نوافذ السبب
class ReasonDialog(QDialog):
    """تعديل بيحتاج موافقة المدير: السبب إجباري."""
    def __init__(self, parent, title, summary=""):
        super().__init__(parent); self.setWindowTitle(T("سبب الطلب")); self.setMinimumWidth(460)
        v = QVBoxLayout(self); v.setSpacing(10)
        h = QLabel("<b>%s</b>" % _esc(title)); h.setStyleSheet("font-size:15px"); h.setWordWrap(True); v.addWidget(h)
        if summary:
            s = QLabel(_esc(summary)); s.setStyleSheet("color:%s" % MUTED); s.setWordWrap(True); v.addWidget(s)
        n = QLabel(T("هذا التعديل يحتاج موافقة المدير، ولن يُحفظ قبل موافقته. اكتب سبب الطلب:")); n.setWordWrap(True); v.addWidget(n)
        self.ed = QPlainTextEdit(); self.ed.setFixedHeight(90); v.addWidget(self.ed)
        self.err = QLabel(""); self.err.setStyleSheet("color:%s;font-weight:700" % RED); self.err.hide(); v.addWidget(self.err)
        bt = QHBoxLayout(); bt.addStretch()
        ok = QPushButton(T("إرسال للموافقة")); ok.setObjectName("primary"); ok.clicked.connect(self._ok)
        no = QPushButton(T("إلغاء")); no.clicked.connect(self.reject); bt.addWidget(ok); bt.addWidget(no); v.addLayout(bt)

    def text(self):
        return self.ed.toPlainText().strip()

    def _ok(self):
        if not self.text():
            self.err.setText(T("اكتب سبب الطلب: إجباري")); self.err.show(); return
        self.accept()


class RejectDialog(QDialog):
    def __init__(self, parent):
        super().__init__(parent); self.setWindowTitle(T("رفض")); self.setMinimumWidth(420)
        v = QVBoxLayout(self); v.setSpacing(10)
        h = QLabel("<b>%s</b>" % T("سبب الرفض (اختياري)")); v.addWidget(h)
        self.ed = QPlainTextEdit(); self.ed.setFixedHeight(80); v.addWidget(self.ed)
        bt = QHBoxLayout()
        ok = _button(T("تأكيد الرفض"), "no"); ok.clicked.connect(self.accept)
        back = _button(T("رجوع"), ""); back.clicked.connect(self.reject)
        bt.addWidget(ok, 1); bt.addWidget(back, 1); v.addLayout(bt)

    def text(self):
        return self.ed.toPlainText().strip()


# ---------------------------------------------------------------- بطاقة المدير (الشكل 2)
class _Head(QFrame):
    """رأس البطاقة: تدرّج أحمر/برتقالي بيرمش، نقطة بيضاء، «بانتظار قرارك الآن»، «1 من 3 · منذ دقيقة»، وزر إغلاق."""
    def __init__(self, card):
        super().__init__(card); self.card, self.on = card, True; self.setFixedHeight(46); self.setProperty("royal_fixed", True)
        h = QHBoxLayout(self); h.setContentsMargins(14, 0, 10, 0); h.setSpacing(8)
        self.dot = QLabel(); self.dot.setFixedSize(12, 12)
        self.title = QLabel(T("بانتظار قرارك الآن")); self.title.setStyleSheet("color:#FFFFFF;font-weight:900;font-size:15px;background:transparent")
        self.info = QLabel(""); self.info.setStyleSheet("color:rgba(255,255,255,0.92);font-size:12.5px;font-weight:700;background:transparent")
        self.x = QPushButton("×"); self.x.setFixedSize(26, 26); self.x.setCursor(Qt.PointingHandCursor); self.x.setToolTip(T("إخفاء حتى التذكير التالي"))
        self.x.setStyleSheet("QPushButton{background:transparent;color:#FFFFFF;border:none;font-size:20px;font-weight:900}QPushButton:hover{color:#FDE68A}")
        h.addWidget(self.dot); h.addWidget(self.title); h.addStretch(1); h.addWidget(self.info); h.addWidget(self.x)
        self.paint_state()

    def blink(self):
        self.on = not self.on; self.paint_state()

    def paint_state(self):
        a, b = (RED, ORANGE) if self.on else ("#BE123C", "#EA580C")
        self.setStyleSheet("_Head{background:qlineargradient(x1:1,y1:0,x2:0,y2:0,stop:0 %s,stop:1 %s);border-top-left-radius:14px;border-top-right-radius:14px}" % (a, b))
        self.dot.setStyleSheet("background:%s;border-radius:6px;border:2px solid #FFFFFF" % ("#FFFFFF" if self.on else "#FCA5A5"))


class ManagerCard(QFrame):
    """بطاقة الطلب الحالي مع حواف الطلبات اللي وراه و«+N»."""
    approve = Signal(int)
    reject = Signal(int)
    later = Signal(int, object)
    show_all = Signal()
    closed = Signal()

    def __init__(self, parent):
        super().__init__(parent); self.setObjectName("aprcard"); self.setProperty("royal_fixed", True)
        self.req, self.total, self.late = None, 0, False
        self.setFixedWidth(CARD_W)
        outer = QVBoxLayout(self); outer.setContentsMargins(0, 0, 0, 0); outer.setSpacing(0)
        self.head = _Head(self); outer.addWidget(self.head)
        self.head.x.clicked.connect(self.closed.emit)
        body = QFrame(); body.setObjectName("aprbody"); outer.addWidget(body)
        v = QVBoxLayout(body); v.setContentsMargins(18, 14, 18, 14); v.setSpacing(10)
        who = QHBoxLayout(); who.setSpacing(12)
        self.av = QLabel(); self.av.setFixedSize(52, 52); self.av.setAlignment(Qt.AlignCenter)
        self.av.setStyleSheet("background:%s;color:#FFFFFF;border-radius:26px;border:3px solid #FECDD3;font-size:22px;font-weight:900" % RED)
        nv = QVBoxLayout(); nv.setSpacing(2)
        self.name = QLabel(); self.name.setStyleSheet("font-size:17px;font-weight:900;color:%s" % INK)
        self.what = QLabel(); self.what.setWordWrap(True); self.what.setStyleSheet("font-size:13px;color:%s" % MUTED)
        nv.addWidget(self.name); nv.addWidget(self.what)
        who.addWidget(self.av, 0, Qt.AlignTop); who.addLayout(nv, 1); v.addLayout(who)
        box = QFrame(); box.setObjectName("aprdiff"); box.setStyleSheet("QFrame#aprdiff{background:#F8FAFC;border:1px solid #E2E8F0;border-radius:12px}QFrame#aprdiff QLabel{background:transparent}")
        bh = QHBoxLayout(box); bh.setContentsMargins(14, 8, 14, 10); bh.setSpacing(10)
        self.old_cap, self.old = QLabel(T("قبل")), QLabel()
        self.new_cap, self.new = QLabel(T("بعد")), QLabel()
        for cap in (self.old_cap, self.new_cap):
            cap.setAlignment(Qt.AlignCenter); cap.setStyleSheet("color:#94A3B8;font-size:12px")
        for lab in (self.old, self.new):
            lab.setAlignment(Qt.AlignCenter); lab.setWordWrap(True); lab.setTextFormat(Qt.RichText)
        ov, nv2 = QVBoxLayout(), QVBoxLayout()
        ov.setSpacing(0); nv2.setSpacing(0)
        ov.addWidget(self.old_cap); ov.addWidget(self.old); nv2.addWidget(self.new_cap); nv2.addWidget(self.new)
        arr = QLabel("←" if not QApplication.isRightToLeft() else "→"); arr.setStyleSheet("color:#CBD5E1;font-size:20px"); arr.setAlignment(Qt.AlignCenter)
        bh.addLayout(nv2, 1); bh.addWidget(arr); bh.addLayout(ov, 1)        # بالعربي: الجديد يمين، القديم يسار
        v.addWidget(box)
        self.why = QLabel(); self.why.setWordWrap(True); self.why.setStyleSheet("font-size:12.5px;color:%s" % MUTED); v.addWidget(self.why)
        bt = QHBoxLayout(); bt.setSpacing(8)
        self.ok_b = _button(T("موافقة"), "ok"); self.no_b = _button(T("رفض"), "no"); self.later_b = _button(T("لاحقاً"), "")
        self.ok_b.clicked.connect(lambda: self.req and self.approve.emit(int(self.req["id"])))
        self.no_b.clicked.connect(lambda: self.req and self.reject.emit(int(self.req["id"])))
        self.later_b.clicked.connect(self.later_menu)
        bt.addWidget(self.ok_b, 3); bt.addWidget(self.no_b, 2); bt.addWidget(self.later_b, 2); v.addLayout(bt)
        self.all_b = QPushButton(); self.all_b.setCursor(Qt.PointingHandCursor); self.all_b.setFlat(True)
        self.all_b.setStyleSheet("QPushButton{background:transparent;border:none;color:#1D4ED8;font-weight:800;font-size:12.5px}QPushButton:hover{text-decoration:underline}")
        self.all_b.clicked.connect(self.show_all.emit); v.addWidget(self.all_b, 0, Qt.AlignHCenter)
        self.set_border(False)

    def set_border(self, late):
        self.late = bool(late)
        col = RED if late else "#F59E0B"
        self.setStyleSheet("QFrame#aprcard{background:#FFFFFF;border:%dpx solid %s;border-radius:16px}"
                           "QFrame#aprbody{background:transparent;border:none}QFrame#aprbody QLabel{background:transparent}" % (3 if late else 2, col))

    def set_req(self, req, idx, total, now=None):
        self.req, self.total = req, total
        nm = str(req.get("usr_name") or req.get("usr") or "?")
        self.av.setText(nm[:1]); self.name.setText(nm)
        self.what.setText(T("يطلب: %s") % _what(req))
        o, n = T(str(req.get("old_txt") or "")), T(str(req.get("new_txt") or ""))
        if o[:11] == n[:11] and len(o) >= 16 and o[4:5] == "-" and o[10:11] == " ":
            o, n = o[11:], n[11:]                     # نفس اليوم: الوقت بس بخط كبير، واليوم بسطر السبب
        big = max(len(o), len(n)) <= 14
        fs = 26 if big else 14
        self.old.setText("<span style='color:%s;font-size:%dpx;font-weight:800;text-decoration:line-through'>%s</span>"
                         % (RED, fs - (4 if big else 0), ("\u2066%s\u2069" % _esc(o)) if o else T("لا شيء")))
        self.new.setText("<span style='color:%s;font-size:%dpx;font-weight:900'>%s</span>"
                         % (GREEN, fs, ("\u2066%s\u2069" % _esc(n)) if n else (T("حذف") if req.get("op") == "punch.delete" else T("لا شيء"))))
        self.why.setText("%s  ·  %s" % (str(req.get("created") or "")[:16], T("السبب: %s") % _esc(req.get("reason") or "")))
        m = age_min(req, now)
        self.set_border(m >= 10)
        self.head.info.setText("%s  ·  %s" % (T("%d من %d") % (idx + 1, total), age_text(req, now, waiting=m >= 10)))
        self.all_b.setText(T("عرض الكل (%d)") % total if total > 1 else T("عرض الكل"))
        self.adjustSize()

    def later_menu(self):
        if not self.req:
            return
        m = later_menu(self, getattr(self.window(), "repo", None))
        got = m.exec(self.later_b.mapToGlobal(QPoint(0, self.later_b.height() + 2)))
        if got is not None and got.data() is not None:
            self.later.emit(int(self.req["id"]), got.data())

def later_menu(parent, repo=None):
    """قائمة «لاحقاً»: بعد 10 دقائق، بعد ساعة، نهاية الدوام، غداً صباحاً (مع وقت الرجوع)."""
    m = QMenu(parent); m.setObjectName("aprlater")
    m.setStyleSheet("QMenu{background:#FFFFFF;border:1px solid #D5DCE6;border-radius:10px;padding:6px}"
                    "QMenu::item{padding:9px 22px;border-radius:8px;font-size:14px;font-weight:700;color:%s}"
                    "QMenu::item:selected{background:#EEF4FF;color:#1D4ED8}" % INK)
    today = datetime.now().date()
    for txt, when in snooze_choices(repo):
        a = m.addAction("%s\t%s" % (txt, when.strftime("%H:%M") if when.date() == today else when.strftime("%H:%M  %d/%m")))
        a.setData(when)
    return m


class _Edges(QWidget):
    """حواف الطلبات المكدّسة ورا البطاقة و«+N»."""
    def __init__(self, parent):
        super().__init__(parent); self.n = 0; self.setAttribute(Qt.WA_TransparentForMouseEvents)

    def paintEvent(self, _):
        if self.n <= 0:
            return
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        r = QRectF(self.rect())
        for k in range(min(self.n, 2), 0, -1):
            rr = QRectF(r.x() + 8 * k, r.y() + 0, r.width() - 16 * k, r.height() - 2)
            p.setPen(QPen(QColor("#F5C38B" if k == 1 else "#F8DDBA"), 1.5)); p.setBrush(QColor("#FFF7ED" if k == 1 else "#FFFBF5"))
            p.drawRoundedRect(rr.adjusted(0, 6 * k, 0, 0), 14, 14)
        p.end()


class CornerHost(QWidget):
    """الحاوية الشفافة بالزاوية تحت الجرس: بطاقة المدير وبطاقات صاحب الطلب تحتها."""
    def __init__(self, win, center):
        super().__init__(win); self.win, self.center, self.repo = win, center, center.repo
        self.setAttribute(Qt.WA_TranslucentBackground); self.setObjectName("aprhost")
        self.v = QVBoxLayout(self); self.v.setContentsMargins(10, 4, 10, 16); self.v.setSpacing(12)
        self.mgr_wrap = QWidget(); mw = QVBoxLayout(self.mgr_wrap); mw.setContentsMargins(0, 0, 0, 14); mw.setSpacing(0)
        self.edges = _Edges(self.mgr_wrap)
        self.card = ManagerCard(self); mw.addWidget(self.card)
        _shadow(self.card, QColor(225, 29, 72, 110), 40, 4)
        self.more = QLabel(self.mgr_wrap); self.more.setAlignment(Qt.AlignCenter); self.more.setFixedSize(34, 24)
        self.more.setStyleSheet("background:%s;color:#FFFFFF;border-radius:12px;font-weight:900;font-size:12px;border:2px solid #FFFFFF" % INK); self.more.hide()
        self.v.addWidget(self.mgr_wrap); self.mgr_wrap.hide()
        self.usr = QVBoxLayout(); self.usr.setSpacing(10); self.v.addLayout(self.usr)
        self.hide()

    def set_stack(self, n_behind):
        self.edges.n = n_behind
        self.more.setVisible(n_behind > 0); self.more.setText("+%d" % n_behind)

    def relayout(self):
        """مكان الحاوية: تحت شريط القوائم، وطرفها عند الجرس (يسار بالعربي، يمين بالإنجليزي)."""
        has = (not self.mgr_wrap.isHidden()) or self.usr.count() > 0
        if not has:
            self.hide(); return
        self.v.activate(); self.adjustSize()
        w = CARD_W + 20
        self.resize(w, self.sizeHint().height())
        cw = self.card.geometry()
        self.edges.setGeometry(cw.x(), cw.y() + 6, cw.width(), cw.height() + 8); self.edges.lower()
        self.more.move(cw.x() + 14 if self.layoutDirection() == Qt.RightToLeft else cw.right() - 48, cw.bottom() - 4)
        self.more.raise_()
        self.move(self.anchor())
        self.show(); self.raise_()

    def anchor(self):
        win = self.win
        y = 150
        try:
            nr = getattr(win, "navrow", None)
            if nr is not None and nr.isVisible():
                y = nr.mapTo(win, QPoint(0, nr.height())).y() + 4
            bell = getattr(win, "bell_btn", None)
            if bell is not None and bell.isVisible():
                bx = bell.mapTo(win, QPoint(0, 0)).x()
                if QApplication.isRightToLeft():
                    x = max(8, min(bx + bell.width() + 10 - self.width(), win.width() - self.width() - 8))
                else:
                    x = max(8, min(bx - 10, win.width() - self.width() - 8))
                return QPoint(x, y)
        except RuntimeError:
            pass
        return QPoint(8 if QApplication.isRightToLeft() else max(8, win.width() - self.width() - 8), y)

    def slide_in(self):
        """البطاقة بتنزل من تحت الجرس (حركة قصيرة)."""
        end = self.anchor(); start = QPoint(end.x(), end.y() - 36)
        self.move(start)
        a = QPropertyAnimation(self, b"pos", self); a.setDuration(260); a.setStartValue(start); a.setEndValue(end)
        a.setEasingCurve(QEasingCurve.OutCubic); a.start(); self._anim = a


# ---------------------------------------------------------------- بطاقات صاحب الطلب
class ReqCard(QFrame):
    """بطاقة صاحب الطلب: صفراء (بانتظار)، خضراء (تمت الموافقة، بتختفي لحالها)، حمراء (رُفض، بترمش لحد «تم الاطلاع»)."""
    done = Signal(int)

    def __init__(self, req, parent=None):
        super().__init__(parent); self.req = req; self.rid = int(req["id"]); self.collapsed = False; self._on = True
        self.setObjectName("aprreq"); self.setProperty("royal_fixed", True); self.setFixedWidth(CARD_W)
        st = req.get("status")
        self.kind = "ok" if st == "approved" else "no" if st == "rejected" else "wait"
        self.color = {"ok": GREEN, "no": RED, "wait": AMBER}[self.kind]
        v = QVBoxLayout(self); v.setContentsMargins(14, 12, 14, 12); v.setSpacing(8)
        h = QHBoxLayout(); h.setSpacing(12)
        self.ic = QLabel({"ok": "✓", "no": "×", "wait": "◷"}[self.kind]); self.ic.setFixedSize(40, 40); self.ic.setAlignment(Qt.AlignCenter)
        self.ic.setStyleSheet("background:%s;color:#FFFFFF;border-radius:12px;font-size:20px;font-weight:900" % self.color)
        tv = QVBoxLayout(); tv.setSpacing(3)
        title = {"ok": T("تمت الموافقة وحُفظ التعديل"), "no": T("رُفض الطلب"), "wait": T("بانتظار موافقة المدير")}[self.kind]
        self.title = QLabel(title); self.title.setStyleSheet("font-size:15px;font-weight:900;color:%s" % INK)
        self.msg = QLabel(self._message()); self.msg.setWordWrap(True); self.msg.setTextFormat(Qt.RichText)
        self.msg.setStyleSheet("font-size:12.5px;color:#334155")
        tv.addWidget(self.title); tv.addWidget(self.msg)
        h.addWidget(self.ic, 0, Qt.AlignTop); h.addLayout(tv, 1)
        self.x = QPushButton("−" if self.kind == "wait" else "×"); self.x.setFixedSize(24, 24); self.x.setCursor(Qt.PointingHandCursor)
        self.x.setToolTip(T("تصغير") if self.kind == "wait" else T("إغلاق"))
        self.x.setStyleSheet("QPushButton{background:transparent;border:none;color:#94A3B8;font-size:18px;font-weight:900}QPushButton:hover{color:%s}" % INK)
        self.x.clicked.connect(self.toggle if self.kind == "wait" else self.finish)
        h.addWidget(self.x, 0, Qt.AlignTop); v.addLayout(h)
        if self.kind == "no":
            bt = QHBoxLayout(); bt.addStretch(1)
            seen = _button(T("تم الاطلاع"), ""); seen.clicked.connect(self.finish); bt.addWidget(seen); v.addLayout(bt)
            self._t = QTimer(self); self._t.timeout.connect(self._blink); self._t.start(600)
        if self.kind == "ok":
            self.bar = QFrame(); self.bar.setFixedHeight(4); self.bar.setStyleSheet("background:%s;border-radius:2px" % GREEN); v.addWidget(self.bar)
            QTimer.singleShot(TOAST_MS, self.finish)
        self._paint()
        _shadow(self, QColor(self.color) if self.kind == "no" else QColor(11, 31, 58, 80), 30, 4)

    def _message(self):
        r = self.req
        what = _esc(_what(r))
        ch = _esc(_summary(r.get("old_txt"), r.get("new_txt")))
        if self.kind == "wait":
            return "%s<br>%s<br><span style='color:%s'>%s</span>" % (what, ch, MUTED, T("لن يُحفظ التعديل قبل موافقة المدير."))
        if self.kind == "ok":
            return "%s<br>%s" % (what, ch)
        rr = str(r.get("reject_reason") or "").strip()
        return "%s<br>%s<br><b>%s</b> %s<br>%s" % (what, ch, T("سبب الرفض:"), _esc(rr) if rr else T("لم يُذكر سبب"),
                                                   T("بقيت البيانات على قيمتها السابقة."))

    def _paint(self):
        bw = 3 if (self.kind == "no" and self._on) else 2 if self.kind == "no" else 1.5
        col = self.color if (self.kind != "no" or self._on) else "#FDA4AF"
        bg = "#FFFBEB" if self.kind == "wait" else "#FFFFFF"
        self.setStyleSheet("QFrame#aprreq{background:%s;border:%spx solid %s;border-radius:14px}QFrame#aprreq QLabel{background:transparent;border:none}" % (bg, bw, col))

    def _blink(self):
        self._on = not self._on; self._paint()

    def toggle(self):
        """البطاقة الصفراء بتتصغّر لسطر واحد وبترجع."""
        self.collapsed = not self.collapsed
        self.msg.setVisible(not self.collapsed)
        self.x.setText("+" if self.collapsed else "−"); self.x.setToolTip(T("توسيع") if self.collapsed else T("تصغير"))
        self.adjustSize()
        p = self.parent()
        if hasattr(p, "relayout"):
            p.relayout()

    def finish(self):
        self.done.emit(self.rid)


# ---------------------------------------------------------------- المنسّق
class Center(QObject):
    """منسّق الموافقات بالنافذة الرئيسية: فحص كل 30 ثانية بالخلفية، بطاقة المدير، بطاقات صاحب الطلب، والجرس."""
    changed = Signal(int)                       # عدد الطلبات المعلّقة اللي بيقرّر فيها هالمستخدم

    def __init__(self, win):
        super().__init__(win); self.win, self.repo = win, win.repo
        self.queue = []                         # الطلبات المعلّقة المعروضة (بلا المؤجّلة)، الأقدم أولاً
        self.count = 0                          # كل المعلّقة (مع المؤجّلة) للجرس
        self.first_seen, self.last_shown, self.known = {}, {}, set()
        self.hidden_until = 0.0                 # «×» بيخبي البطاقة لحد التذكير التالي
        self.mine = {}                          # rid → ReqCard
        self.closed_mine = set()
        self._busy = False
        self.host = CornerHost(win, self)
        c = self.host.card
        c.approve.connect(self.do_approve); c.reject.connect(self.do_reject); c.later.connect(self.do_later)
        c.show_all.connect(self.open_page); c.closed.connect(self.hide_card)
        self._blink = QTimer(self); self._blink.timeout.connect(c.head.blink); self._blink.start(550)
        self._t = QTimer(self); self._t.timeout.connect(self.poll); self._t.start(POLL_MS)
        self._r = QTimer(self); self._r.timeout.connect(self._remind_tick); self._r.start(60000)
        win.installEventFilter(self)
        QTimer.singleShot(2500, self.poll)

    # ---- من بيقرّر
    def user(self):
        return getattr(self.win, "user", None) or {}

    def username(self):
        return str(self.user().get("username") or "")

    def is_decider(self):
        u = self.user()
        if perms.is_admin_user(u) or "*" in (getattr(self.win, "granted", None) or ()):
            return True
        return approvals.is_approver(self.repo, self.username())

    # ---- الفحص بالخلفية
    def _bg(self, fn, cb):
        from . import pages as P
        if P.SYNC:
            try:
                r = fn()
            except Exception:
                r = None
            return cb(r)

        def run():
            try:
                r = fn()
            except Exception:
                r = None
            try:
                self.win.ui_call.emit(lambda: cb(r))
            except RuntimeError:
                pass
        threading.Thread(target=run, daemon=True).start()

    def fetch(self):
        u, un = self.user(), self.username()
        dec = self.is_decider()
        allp = approvals.pending(self.repo, u) if dec else []
        sn = approvals.snoozed(self.repo, un) if allp else set()
        return {"pending": [r for r in allp if r["id"] not in sn], "count": len(allp), "mine": approvals.mine(self.repo, un, only_unseen=True)}

    def poll(self):
        if self._busy or getattr(self, "_stopped", False):
            return
        if getattr(self.win, "_locked", False):
            return
        self._busy = True

        def done(res):
            self._busy = False
            if res is not None:
                self.apply(res)
        self._bg(self.fetch, done)

    def stop(self):
        self._stopped = True
        for t in (self._t, self._r, self._blink):
            try:
                t.stop()
            except RuntimeError:
                pass

    # ---- تطبيق النتيجة على الواجهة
    def apply(self, res, now=None):
        now = now or time.time()
        pend = list(res.get("pending") or [])
        self.count = int(res.get("count") or len(pend))
        new = [r for r in pend if r["id"] not in self.known]
        self.known |= {r["id"] for r in pend}
        for r in pend:
            self.first_seen.setdefault(r["id"], _ts(r.get("created")))
        self.queue = pend
        if new:
            self.hidden_until = 0.0
            for r in new:
                self.last_shown[r["id"]] = now
        self.show_queue(animate=bool(new))
        if new:
            self.attention()
        self.apply_mine(res.get("mine") or [])
        self.changed.emit(self.count)

    def show_queue(self, animate=False, now=None):
        h = self.host
        if not self.queue or time.time() < self.hidden_until:
            h.mgr_wrap.hide(); h.relayout(); return
        h.card.set_req(self.queue[0], 0, len(self.queue), now)
        h.set_stack(len(self.queue) - 1)
        h.mgr_wrap.show(); h.relayout()
        if animate:
            h.slide_in()

    def attention(self):
        """صوت قصير، ووميض بشريط المهام لو البرنامج مصغّر."""
        try:
            from . import notify
            notify.play_sound(self.repo)
        except Exception:
            pass
        try:
            if self.win.isMinimized() or not self.win.isActiveWindow():
                QApplication.alert(self.win, 0)
        except RuntimeError:
            pass

    def _remind_tick(self, now=None):
        """طلب ما انرد عليه: يرجع يطلع بعد 10 دقائق ثم كل ساعة، بإطار أحمر و«ينتظر منذ…»."""
        now = now or time.time()
        due = [r for r in self.queue if remind_due(self.first_seen.get(r["id"], now), self.last_shown.get(r["id"], now), now)]
        if not due:
            if not self.host.mgr_wrap.isHidden() and self.queue:
                self.host.card.set_req(self.queue[0], 0, len(self.queue))      # تحديث «منذ…»
            return False
        for r in due:
            self.last_shown[r["id"]] = now
        self.hidden_until = 0.0
        if self.queue and due[0] is not self.queue[0]:
            self.queue.remove(due[0]); self.queue.insert(0, due[0])
        self.show_queue(animate=True)
        self.attention()
        return True

    def hide_card(self):
        self.hidden_until = time.time() + FIRST_REMIND
        self.host.mgr_wrap.hide(); self.host.relayout()

    def reveal(self):
        """من الجرس: يرجّع البطاقة فوراً لو في طلبات. يرجع True لو انعرضت."""
        if not self.queue:
            return False
        self.hidden_until = 0.0; self.show_queue(animate=True); return True

    def _drop(self, rid):
        self.queue = [r for r in self.queue if int(r["id"]) != int(rid)]
        self.count = max(0, self.count - 1)
        self.show_queue(animate=bool(self.queue))
        self.changed.emit(self.count)

    # ---- القرارات
    def do_approve(self, rid, parent=None):
        from . import pages as P
        try:
            approvals.approve(self.repo, self.user(), rid)
        except ValueError as ex:
            P.say(parent or self.win, T("تعذّرت الموافقة على الطلب: %s") % T(str(ex)), True)
            return False
        self._drop(rid); self._changed_data()
        return True

    def do_reject(self, rid, parent=None, reason=None):
        from . import pages as P
        if reason is None:
            reason = ask_reject_reason(parent or self.win)
            if reason is None:
                return False
        try:
            approvals.reject(self.repo, self.user(), rid, reason)
        except ValueError as ex:
            P.say(parent or self.win, str(ex), True); return False
        self._drop(rid)
        return True

    def do_later(self, rid, when):
        approvals.snooze(self.repo, self.username(), rid, until=when)
        self._drop(rid)
        self.count += 1                                     # المؤجّل بيضل معلّق (الجرس بيضل يضوي)
        self.changed.emit(self.count)

    def _changed_data(self):
        try:
            self.win.data_changed()
        except Exception:
            pass

    def open_page(self):
        try:
            self.win.open("approvals")
        except Exception:
            pass

    # ---- جهة صاحب الطلب
    def submitted(self, rid):
        req = approvals.get(self.repo, rid)
        if req:
            self.apply_mine([req] + [c.req for c in self.mine.values() if c.rid != rid], replace=False)

    def apply_mine(self, rows, replace=True):
        rows = [r for r in rows if int(r["id"]) not in self.closed_mine]
        by_id = {int(r["id"]): r for r in rows}
        for rid, card in list(self.mine.items()):
            r = by_id.get(rid)
            if r is None:
                if replace and card.kind == "wait":         # انلغى أو انحذف
                    self._remove_mine(rid)
                continue
            if r.get("status") != card.req.get("status"):  # تغيّرت الحالة: بطاقة جديدة بلونها
                self._remove_mine(rid)
        for r in rows:
            rid = int(r["id"])
            if rid in self.mine or r.get("status") == "cancelled":
                continue
            c = ReqCard(r, self.host); c.done.connect(self._mine_done)
            self.mine[rid] = c; self.host.usr.addWidget(c)
            if r.get("status") != "pending":
                self.attention()
        self.host.relayout()

    def _remove_mine(self, rid):
        c = self.mine.pop(rid, None)
        if c is not None:
            self.host.usr.removeWidget(c); c.hide(); c.deleteLater()

    def _mine_done(self, rid):
        c = self.mine.get(rid)
        if c is None:
            return
        if c.kind == "wait":
            return
        try:
            approvals.mark_seen(self.repo, rid, self.username())
        except Exception:
            pass
        self.closed_mine.add(rid)
        self._remove_mine(rid); self.host.relayout()

    # ---- مكان البطاقات مع تغيّر حجم النافذة
    def eventFilter(self, o, e):
        from PySide6.QtCore import QEvent
        if o is self.win and e.type() in (QEvent.Resize, QEvent.LayoutDirectionChange) and self.host.isVisible():
            QTimer.singleShot(0, self.host.relayout)
        return False


# ---------------------------------------------------------------- صفحة «طلبات الموافقة»
def _page_base():
    from .pages import Page
    return Page


class ApprovalsPage(_page_base()):
    PEND_H = ["", "التاريخ", "مقدم الطلب", "الطلب", "القيمة السابقة", "القيمة الجديدة", "السبب", "منذ"]
    HIST_H = ["التاريخ", "مقدم الطلب", "الطلب", "القيمة السابقة", "القيمة الجديدة", "الحالة", "بواسطة", "سبب الرفض"]

    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "طلبات الموافقة", "تعديلات المستخدمين التي تنتظر قرارك، وآخر القرارات")
        from . import pages as P, uikit
        self.win = win; self.rows = []
        top = QHBoxLayout(); top.setSpacing(8)
        self.cnt = QLabel(); self.cnt.setStyleSheet("font-size:15px;font-weight:900;color:%s" % RED); top.addWidget(self.cnt); top.addStretch(1)
        self.ok_sel = _button(T("موافقة على المحدد"), "ok"); self.ok_sel.clicked.connect(self.approve_selected)
        self.no_sel = _button(T("رفض المحدد"), "no"); self.no_sel.clicked.connect(self.reject_selected)
        self.later_sel = _button(T("لاحقاً"), ""); self.later_sel.clicked.connect(self.later_selected)
        rb = P.btn("تحديث", self.refresh)
        for b in (self.ok_sel, self.no_sel, self.later_sel, rb):
            top.addWidget(b)
        p1 = uikit.panel("بانتظار القرار"); p1.body.addLayout(top)
        self.t = P.make_table(self.PEND_H); self.t.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.t.setColumnWidth(0, 34); p1.body.addWidget(self.t, 1)
        self.v.addWidget(p1, 3)
        p2 = uikit.panel("آخر القرارات")
        self.h = P.make_table(self.HIST_H); p2.body.addWidget(self.h, 1)
        self.v.addWidget(p2, 2)
        self.refresh()

    def _center(self):
        return getattr(self.win, "apr", None)

    def _user(self):
        return getattr(self.win, "user", None) or {}

    def refresh(self):
        from . import pages as P
        u = self._user()
        self.rows = approvals.pending(self.repo, u) if u else []
        sn = approvals.snoozed(self.repo, str(u.get("username") or "")) if u else set()
        self.t.setRowCount(len(self.rows))
        now = time.time()
        for i, r in enumerate(self.rows):
            ck = QTableWidgetItem(); ck.setFlags(Qt.ItemIsUserCheckable | Qt.ItemIsEnabled | Qt.ItemIsSelectable); ck.setCheckState(Qt.Unchecked)
            ck.setData(Qt.UserRole, int(r["id"])); self.t.setItem(i, 0, ck)
            later = (" (%s)" % T("مؤجَّل")) if r["id"] in sn else ""
            vals = [str(r.get("created") or "")[:16], r.get("usr_name") or r.get("usr"), _what(r), r.get("old_txt") or "",
                    r.get("new_txt") or "", r.get("reason") or "", age_text(r, now) + later]
            for j, val in enumerate(vals, 1):
                it = QTableWidgetItem(str(val)); it.setData(Qt.UserRole, int(r["id"]))
                if j == 4:
                    it.setForeground(QColor(RED)); f = it.font(); f.setStrikeOut(True); it.setFont(f)
                elif j == 5:
                    it.setForeground(QColor(GREEN)); f = it.font(); f.setBold(True); it.setFont(f)
                self.t.setItem(i, j, it)
        self.cnt.setText(T("%d طلب بانتظار قرارك") % len(self.rows) if self.rows else T("لا توجد طلبات بانتظار قرارك"))
        for b in (self.ok_sel, self.no_sel, self.later_sel):
            b.setEnabled(bool(self.rows))
        hist = [x for x in self._history() if x["status"] != "pending"][:100]
        self.h.setRowCount(len(hist))
        for i, r in enumerate(hist):
            vals = [str(r.get("decided") or r.get("created") or "")[:16], r.get("usr_name") or r.get("usr"), _what(r), r.get("old_txt") or "",
                    r.get("new_txt") or "", T(r.get("status_label") or ""), r.get("decided_by") or "", r.get("reject_reason") or ""]
            for j, val in enumerate(vals):
                it = QTableWidgetItem(str(val))
                if j == 5:
                    it.setForeground(QColor({"approved": GREEN, "rejected": RED}.get(r.get("status"), MUTED)))
                self.h.setItem(i, j, it)

    def _history(self):
        u = self._user()
        rows = approvals.recent(self.repo, 150)
        un = str(u.get("username") or "")
        return [r for r in rows if r.get("decided_by") == un or approvals.can_decide(self.repo, u, r)]

    def selected_ids(self):
        ids = []
        for i in range(self.t.rowCount()):
            it = self.t.item(i, 0)
            if it is not None and (it.checkState() == Qt.Checked or self.t.selectionModel().isRowSelected(i, self.t.rootIndex())):
                ids.append(int(it.data(Qt.UserRole)))
        return ids

    def _need_sel(self):
        from . import pages as P
        ids = self.selected_ids()
        if not ids:
            P.say(self, "حدّد طلباً أو أكثر من الجدول أولاً")
        return ids

    def approve_selected(self):
        from . import pages as P
        ids = self._need_sel()
        if not ids:
            return
        ok, errs = 0, []
        c = self._center()
        for rid in ids:
            try:
                approvals.approve(self.repo, self._user(), rid); ok += 1
                if c is not None:
                    c._drop(rid)
            except ValueError as ex:
                errs.append("#%d: %s" % (rid, T(str(ex))))
        if c is not None and ok:
            c._changed_data()
        self.refresh()
        if errs:
            P.say(self, T("تمت الموافقة على %d، وتعذّرت على %d:") % (ok, len(errs)) + "\n" + "\n".join(errs[:10]), True)

    def reject_selected(self):
        ids = self._need_sel()
        if not ids:
            return
        reason = ask_reject_reason(self)
        if reason is None:
            return
        c = self._center()
        for rid in ids:
            try:
                approvals.reject(self.repo, self._user(), rid, reason)
                if c is not None:
                    c._drop(rid)
            except ValueError:
                pass
        self.refresh()

    def later_selected(self):
        ids = self._need_sel()
        if not ids:
            return
        m = later_menu(self, self.repo)
        got = m.exec(self.later_sel.mapToGlobal(QPoint(0, self.later_sel.height() + 2)))
        if got is None or got.data() is None:
            return
        un = str(self._user().get("username") or "")
        c = self._center()
        for rid in ids:
            approvals.snooze(self.repo, un, rid, until=got.data())
        if c is not None:
            c.poll()
        self.refresh()
