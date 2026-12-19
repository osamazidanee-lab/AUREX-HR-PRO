# -*- coding: utf-8 -*-
"""100.33.0 — الإشعارات: جرس بالرأس بيضوي وعليه العدد لحد ما تشوفها، وصوت تنبيه، وتذكير يومي
«بكرة مين ما عنده دوام» (إجازة أسبوعية، إجازة معتمدة، عطلة) مع: شفته · ذكّرني بعد ساعة · اكتم اليوم · احذف.

الإشعارات محفوظة بالإعدادات لكل مستخدم (notif_<user>)، والإعدادات العامة:
    notif_sound (1/0) · notif_glow (1/0) · notif_tmr (1/0) · notif_tmr_at (HH:MM) · notif_repeat (دقائق، 0 = لا) ·
    notif_quiet (1/0) · notif_quiet_from / notif_quiet_to (HH:MM)."""
import json
import time
from datetime import date, datetime, timedelta

from PySide6.QtCore import QObject, QRectF, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QPainter, QPen
from PySide6.QtWidgets import (QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from ..i18n import T

KIND_LABEL = {"weekly": ("", "إجازة أسبوعية", "#EEF4FF", "#1E3A8A"), "leave": ("", "إجازة معتمدة", "#FFF7ED", "#B45309"),
              "holiday": ("", "عطلة رسمية", "#F0FDF4", "#166534")}
DEFAULTS = {"notif_sound": "1", "notif_glow": "1", "notif_tmr": "1", "notif_tmr_at": "14:00", "notif_repeat": "60",
            "notif_quiet": "0", "notif_quiet_from": "22:00", "notif_quiet_to": "07:00"}


def cfg(repo, k):
    try:
        v = repo.setting(k, "")
    except Exception:
        v = ""
    return v if v not in (None, "") else DEFAULTS.get(k, "")


def _mins(hhmm):
    try:
        h, m = str(hhmm).split(":")[:2]
        return int(h) * 60 + int(m)
    except (ValueError, TypeError):
        return 0


def in_quiet(repo, now=None):
    if cfg(repo, "notif_quiet") != "1":
        return False
    now = now or datetime.now(); m = now.hour * 60 + now.minute
    a, b = _mins(cfg(repo, "notif_quiet_from")), _mins(cfg(repo, "notif_quiet_to"))
    return (a <= m < b) if a <= b else (m >= a or m < b)


def play_sound(repo):
    """صوت الإشعار — جرس ويندوز إذا متوفر، غير هيك صوت النظام العادي. ما بيرن بساعات الهدوء."""
    if cfg(repo, "notif_sound") != "1" or in_quiet(repo):
        return False
    try:
        import winsound
        winsound.PlaySound("SystemNotification", winsound.SND_ALIAS | winsound.SND_ASYNC)
        return True
    except Exception:
        try:
            QApplication.beep()
            return True
        except Exception:
            return False


def tomorrow_rows(repo, day=None):
    """[(اسم، نوع، وصف)] للي ما عندهم دوام بكرة (أو بيوم day)."""
    from .. import attendance as A
    day = day or (date.today() + timedelta(days=1))
    rows = []
    for e, kind, desc in A.who_off(repo, day):
        rows.append({"name": e.get("name") or e.get("name_ar") or e.get("code"), "code": str(e.get("code") or ""), "kind": kind, "desc": desc})
    order = {"weekly": 0, "leave": 1, "holiday": 2}
    rows.sort(key=lambda r: (order.get(r["kind"], 9), r["name"]))
    return day, rows


class Store:
    """قائمة إشعارات مستخدم واحد بالإعدادات."""
    def __init__(self, repo, user):
        self.repo, self.key = repo, "notif_" + str(user or "admin").lower()

    def load(self):
        try:
            v = json.loads(self.repo.setting(self.key, "") or "[]")
            return v if isinstance(v, list) else []
        except (ValueError, TypeError):
            return []

    def save(self, items):
        self.repo.set_setting(self.key, json.dumps(items[-60:], ensure_ascii=False))

    def add(self, item):
        items = [x for x in self.load() if x.get("id") != item.get("id")]
        items.append(item); self.save(items); return item

    def update(self, nid, **kw):
        items = self.load()
        for x in items:
            if x.get("id") == nid:
                x.update(kw)
        for x in items[:-3]:                            # الأسماء بتنحفظ بس لآخر الإشعارات — القديمة بيكفيها الملخّص
            if x.get("seen"):
                x.pop("rows", None)
        self.save(items)

    def remove(self, nid):
        self.save([x for x in self.load() if x.get("id") != nid])

    def unseen(self):
        return [x for x in self.load() if not x.get("seen")]


class Center(QObject):
    """منسّق الإشعارات بالنافذة الرئيسية: يفحص كل دقيقة، يرن، يضوّي الجرس، ويفتح نافذة التذكير."""
    changed = Signal(int)

    def __init__(self, win, repo, user):
        super().__init__(win); self.win, self.repo = win, repo
        self.store = Store(repo, user); self.user = str(user or "admin").lower(); self._done = ""; self._open = {}
        self._t = QTimer(self); self._t.timeout.connect(self.tick); self._t.start(60000)
        QTimer.singleShot(6000, self.tick)
        self.changed.emit(len(self.store.unseen()))

    def count(self):
        return len(self.store.unseen())

    def stop(self):
        """يوقف المراقبة (نافذة رئيسية انسكّرت نهائياً)."""
        self._stopped = True
        try:
            self._t.stop()
        except RuntimeError:
            pass

    def tick(self):
        if getattr(self, "_stopped", False):
            return
        w = self.parent()
        if w is not None and hasattr(w, "isVisible") and not w.isVisible() and not getattr(w, "_in_tray", False):
            return                                                # البرنامج مسكّر: ما في إشعارات
        try:
            self._check_tomorrow(); self._check_repeat()
        except Exception:
            pass
        today = date.today().isoformat()
        if getattr(self, "_raises_day", "") != today:             # 100.34.0: الزيادات اللي إجا يومها بتنطبق مرة باليوم
            try:
                n = self.repo.apply_due_changes() if hasattr(self.repo, "apply_due_changes") else 0
                self._raises_day = today
                if n:
                    w = self.win
                    if w is not None and hasattr(w, "data_changed"):
                        w.data_changed()
            except Exception:
                pass
        self.changed.emit(self.count())

    def _check_tomorrow(self, force=False):
        w = self.win                                    # 100.35.3: أسماء المجازين ونوع إجازتهم بس لمين عنده صلاحية الإجازات
        if w is not None and hasattr(w, "can_sec") and not w.can_sec("leaves"):
            return None
        if cfg(self.repo, "notif_tmr") != "1" and not force:
            return None
        now = datetime.now(); today = now.date().isoformat()
        if not force and now.hour * 60 + now.minute < _mins(cfg(self.repo, "notif_tmr_at")):
            return None
        nid = "tmr-" + today
        if not force and (getattr(self, "_done", "") == today or any(x.get("id") == nid for x in self.store.load())):
            return None
        if not force and self.repo.setting(self.mute_key(), "") == today:
            return None
        day, rows = tomorrow_rows(self.repo)
        self._done = today                              # مرة وحدة باليوم — ما بنعيد الحساب كل دقيقة
        if not rows and not force:
            return None
        cnt = {}
        for r in rows:
            cnt[r["kind"]] = cnt.get(r["kind"], 0) + 1
        from .. import attendance as A
        title = T("غداً %s %s") % (T(A.DAYS_AR[day.weekday()]), day.strftime("%d-%m"))
        parts = ["%d %s" % (n, T(KIND_LABEL[k][1])) for k, n in cnt.items() if k in KIND_LABEL]
        item = self.store.add({"id": nid, "t": now.strftime("%Y-%m-%d %H:%M"), "kind": "tomorrow", "title": title,
                               "body": "، ".join(parts) or T("الكل عنده دوام"), "rows": rows, "seen": False, "shown_at": time.time()})
        self.alert(item)
        return item

    def mute_key(self):
        return "notif_mute_" + self.user                # لكل مستخدم، وقيمته تاريخ اليوم (ما بتتراكم)

    def _check_repeat(self):
        rep = int(cfg(self.repo, "notif_repeat") or 0)
        for x in self.store.unseen():
            snooze = float(x.get("snooze") or 0)
            last = float(x.get("shown_at") or 0)
            if (snooze and time.time() >= snooze) or (rep and not snooze and time.time() - last >= rep * 60):
                self.store.update(x["id"], shown_at=time.time(), snooze=0)
                self.alert(x)
                break

    def alert(self, item, popup=True):
        play_sound(self.repo)
        self.changed.emit(self.count())
        if popup and self.win is not None and self.win.isVisible() and not getattr(self.win, "_locked", False):
            self.show_item(item)

    def show_item(self, item, parent=None):
        """نافذة وحدة لكل إشعار — فوق أي نافذة مفتوحة (حتى لا تنحجب خلف نافذة حوار)."""
        old = self._open.get(item.get("id"))
        try:
            if old is not None and old.isVisible():
                old.raise_(); old.activateWindow(); return old
        except RuntimeError:
            pass
        par = parent or QApplication.activeModalWidget() or self.win
        d = ReminderDialog(self, item, par); d.setAttribute(Qt.WA_DeleteOnClose)
        self._open[item.get("id")] = d; d.show(); d.raise_(); d.activateWindow()
        return d

    def seen(self, nid):
        self.store.update(nid, seen=True); self.changed.emit(self.count())

    def snooze(self, nid, minutes=60):
        self.store.update(nid, snooze=time.time() + minutes * 60); self.changed.emit(self.count())

    def mute_today(self, nid=None):
        self.repo.set_setting(self.mute_key(), date.today().isoformat())
        if nid:
            self.store.update(nid, seen=True)
        self.changed.emit(self.count())

    def delete(self, nid):
        self.store.remove(nid); self.changed.emit(self.count())

    def open_panel(self, anchor=None):
        p = PanelDialog(self, self.win); p.exec()


def _row_widget(r):
    w = QFrame(); h = QHBoxLayout(w); h.setContentsMargins(4, 2, 4, 2); h.setSpacing(8)
    av = QLabel((r.get("name") or "?")[:1]); av.setFixedSize(30, 30); av.setAlignment(Qt.AlignCenter); av.setProperty("royal_fixed", True)
    av.setStyleSheet("background:#1A2A66;color:#F3D98B;border-radius:15px;font-weight:900")
    nm = QLabel(r.get("name") or ""); nm.setStyleSheet("font-weight:900;font-size:14px")
    ic, lab, bg, fg = KIND_LABEL.get(r.get("kind"), ("•", r.get("kind") or "", "#F1F5F9", "#334155"))
    txt = T(lab) + ((" · " + T(r["desc"])) if r.get("desc") else "")
    ch = QLabel("%s %s" % (ic, txt)); ch.setProperty("royal_fixed", True)
    ch.setStyleSheet("background:%s;color:%s;border-radius:9px;padding:3px 10px;font-weight:900;font-size:12px" % (bg, fg))
    h.addWidget(av); h.addWidget(nm, 1); h.addWidget(ch)
    return w


class ReminderDialog(QDialog):
    """نافذة التذكير (مثل التصميم ٢٢): العنوان، الأسماء ونوع إجازتهم، والأزرار."""
    def __init__(self, center, item, parent=None):
        super().__init__(parent); self.c, self.item = center, item
        self.setWindowTitle(T("تذكير")); self.setMinimumWidth(520); self.setObjectName("notifdlg")
        self.setWindowFlag(Qt.WindowStaysOnTopHint, True)
        v = QVBoxLayout(self); v.setContentsMargins(0, 0, 0, 12); v.setSpacing(8)
        hd = QFrame(); hd.setObjectName("notifhead"); hd.setProperty("royal_fixed", True)
        hd.setStyleSheet("QFrame#notifhead{background:qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #0B1430,stop:1 #1A2A66);border-bottom:2px solid #C99A2E}"
                         "QFrame#notifhead QLabel{background:transparent;color:#FFFFFF}")
        hh = QHBoxLayout(hd); hh.setContentsMargins(16, 12, 16, 12)
        bell = QLabel(); bell.setPixmap(__import__("zkdesk.gui.design2", fromlist=["pix"]).pix("bell", 26, "#F3D98B"))
        tv = QVBoxLayout(); tv.setSpacing(0)
        t = QLabel("%s · %s" % (T("تذكير"), item.get("title", ""))); t.setStyleSheet("font-size:17px;font-weight:900")
        rows = item.get("rows") or []
        s = QLabel(T("موظفون ليس لديهم دوام غداً: %d") % len(rows) if rows else T("جميع الموظفين لديهم دوام غداً")); s.setStyleSheet("color:#F3D98B;font-weight:800")
        tv.addWidget(t); tv.addWidget(s); hh.addWidget(bell); hh.addLayout(tv, 1)
        snd = QLabel(T("الصوت مفعّل") if cfg(center.repo, "notif_sound") == "1" else T("الصوت مكتوم")); snd.setStyleSheet("font-size:12px;font-weight:700"); hh.addWidget(snd)
        v.addWidget(hd)
        host = QWidget(); hv = QVBoxLayout(host); hv.setContentsMargins(14, 4, 14, 4); hv.setSpacing(4)
        for r in rows:
            hv.addWidget(_row_widget(r))
        hv.addStretch()
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(host); sc.setFrameShape(QFrame.NoFrame)
        sc.setMinimumHeight(min(60 + 38 * len(rows), 360)); v.addWidget(sc, 1)
        note = QLabel(T("يبقى الجرس في الأعلى مضيئاً حتى تضغط «تمت المشاهدة»")); note.setObjectName("hint"); note.setContentsMargins(16, 0, 16, 0); v.addWidget(note)
        bt = QHBoxLayout(); bt.setContentsMargins(14, 0, 14, 0); bt.setSpacing(8)
        for txt, fn, kind in ((T("تمت المشاهدة"), self._seen, "gold"), (T("ذكّرني بعد ساعة"), self._snooze, ""),
                              (T("اكتم اليوم"), self._mute, ""), (T("احذف"), self._delete, "red")):
            b = QPushButton(txt); b.setMinimumHeight(40); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(fn)
            if kind == "gold":
                b.setStyleSheet("QPushButton{background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C99A2E);color:#0B1430;border:none;border-radius:12px;font-weight:900;padding:0 16px}")
                b.setDefault(True)
            elif kind == "red":
                b.setStyleSheet("QPushButton{background:#FEF2F2;color:#B91C1C;border:1px solid #FECACA;border-radius:12px;font-weight:900;padding:0 14px}")
            bt.addWidget(b, 1 if kind == "gold" else 0)
        v.addLayout(bt)

    def _seen(self):
        if self.item.get("id"):
            self.c.seen(self.item["id"])
        self.accept()

    def _snooze(self):
        if self.item.get("id"):
            self.c.snooze(self.item["id"], 60)
        self.accept()

    def _mute(self):
        self.c.mute_today(self.item.get("id")); self.accept()

    def _delete(self):
        if self.item.get("id"):
            self.c.delete(self.item["id"])
        self.accept()


class PanelDialog(QDialog):
    """«كل الإشعارات» — من الجرس."""
    def __init__(self, center, parent=None):
        super().__init__(parent); self.c = center
        self.setWindowTitle(T("الإشعارات")); self.setMinimumSize(560, 480)
        v = QVBoxLayout(self); v.setSpacing(8)
        top = QHBoxLayout(); tl = QLabel(T("كل الإشعارات")); tl.setStyleSheet("font-size:17px;font-weight:900"); top.addWidget(tl); top.addStretch()
        now_b = QPushButton(T("من في إجازة غداً؟")); now_b.clicked.connect(self._now); top.addWidget(now_b)
        allb = QPushButton("✓  " + T("علّم الكل مقروء")); allb.clicked.connect(self._all_seen); top.addWidget(allb)
        v.addLayout(top)
        self.host = QWidget(); self.lv = QVBoxLayout(self.host); self.lv.setSpacing(8)
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setWidget(self.host); sc.setFrameShape(QFrame.NoFrame); v.addWidget(sc, 1)
        self._fill()

    def _fill(self):
        while self.lv.count():
            it = self.lv.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()
        items = list(reversed(self.c.store.load()))
        if not items:
            e = QLabel(T("لا توجد إشعارات.")); e.setObjectName("hint"); self.lv.addWidget(e)
        for x in items:
            f = QFrame(); f.setObjectName("nitem"); f.setProperty("royal_fixed", True)
            f.setStyleSheet("QFrame#nitem{border-radius:14px;border:1.5px solid %s;background:%s}QFrame#nitem QLabel{background:transparent}"
                            % (("#FCD34D", "#FFFBEB") if not x.get("seen") else ("#E2E8F0", "#F8FAFC")))
            h = QHBoxLayout(f); h.setContentsMargins(12, 8, 12, 8)
            t = QLabel("<b>%s</b><br><span style='color:#64748B'>%s · %s</span>" % (x.get("title", ""), x.get("body", ""), x.get("t", "")))
            h.addWidget(t, 1)
            if not x.get("seen"):
                nb = QLabel(T("جديد")); nb.setStyleSheet("background:#EF4444;color:#FFFFFF;border-radius:8px;padding:2px 8px;font-weight:900"); h.addWidget(nb)
            ob = QPushButton(T("فتح")); ob.clicked.connect(lambda _=False, it=x: self._open(it)); h.addWidget(ob)
            db = QPushButton("✕"); db.setToolTip(T("احذف")); db.clicked.connect(lambda _=False, it=x: (self.c.delete(it["id"]), self._fill())); h.addWidget(db)
            self.lv.addWidget(f)
        self.lv.addStretch()

    def _open(self, x):
        d = ReminderDialog(self.c, x, self); d.exec(); self._fill()

    def _now(self):
        w = self.c.win                                  # 100.35.3: أسماء المجازين بس لمين عنده صلاحية الإجازات
        if w is not None and hasattr(w, "can_sec") and not w.can_sec("leaves"):
            from PySide6.QtWidgets import QMessageBox
            QMessageBox.information(self, T("صلاحيات"), T("ليس لديك صلاحية الإجازات، لذا لا يمكنك معرفة من في إجازة غداً.")); return
        day, rows = tomorrow_rows(self.c.repo)
        from .. import attendance as A
        d = ReminderDialog(self.c, {"id": "", "title": T("غداً %s %s") % (T(A.DAYS_AR[day.weekday()]), day.strftime("%d-%m")), "rows": rows}, self)
        d.exec(); self._fill()

    def _all_seen(self):
        for x in self.c.store.unseen():
            self.c.store.update(x["id"], seen=True)
        self.c.changed.emit(self.c.count()); self._fill()


class GlowBell(QWidget):
    """هالة ذهبية بتنبض حول زر الجرس لما يكون في إشعار ما انشاف (مرسومة فوق الزر بدون ما تمسك الماوس)."""
    def __init__(self, btn):
        super().__init__(btn.window()); self.btn, self.on, self.ph = btn, False, 0.0      # فوق كل الرأس حتى ما تنقص الهالة
        self.color = "#E9C46A"                     # 101.1.0: أحمر/برتقالي لما في طلبات موافقة بانتظار القرار
        self.setAttribute(Qt.WA_TransparentForMouseEvents); self.hide()
        self._t = QTimer(self); self._t.timeout.connect(self._step)

    def set_on(self, on):
        self.on = bool(on)
        if self.on:
            self._t.start(60); self.show(); self.raise_()
        else:
            self._t.stop(); self.hide()

    def _step(self):
        self.ph = (self.ph + 0.06) % 1.0
        from PySide6.QtCore import QRect
        tl = self.btn.mapTo(self.parentWidget(), self.btn.rect().topLeft())
        self.setGeometry(QRect(tl, self.btn.size()).adjusted(-7, -7, 7, 7)); self.raise_(); self.update()

    def paintEvent(self, _):
        if not self.on:
            return
        import math
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        a = .5 + .5 * math.sin(self.ph * 2 * math.pi)
        for k, w in ((0, 3.0), (1, 6.0)):
            c = QColor(self.color); c.setAlphaF(max(0.0, (0.75 - .3 * k) * a))
            p.setPen(QPen(c, w)); p.setBrush(Qt.NoBrush)
            p.drawRoundedRect(QRectF(self.rect()).adjusted(2 + k * 2, 2 + k * 2, -2 - k * 2, -2 - k * 2), 16, 16)
