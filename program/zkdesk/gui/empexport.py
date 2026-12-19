# -*- coding: utf-8 -*-
"""100.39.1 — نافذة «تصدير ملف الموظف الكامل» (التصميم المعتمد): ① الأقسام والحقول ② معاينة حية ③ الإخراج.

• كل قسم بمفتاح إظهار/إخفاء، وكل حقل بمربع صح، وترتيب الأقسام بالسحب من ⋮⋮، وقوالب جاهزة + قوالب المستخدم.
• المعاينة نفس رسم الـ PDF والطباعة والصورة بالضبط (empdoc) وبتتحدث فوراً مع كل تغيير.
• وضعين نهاري وليلي بألوان البرنامج، وبتتبدّل مع وضع البرنامج وهي مفتوحة.
• اختيارات كل مستخدم بتنحفظ تلقائياً (empexport.load_cfg / save_cfg)."""
import copy
from datetime import datetime

from PySide6.QtCore import QDate, QPointF, QRectF, QSize, Qt, QTimer, Signal
from PySide6.QtGui import QColor, QFont, QIcon, QPainter, QPen, QPixmap
from PySide6.QtWidgets import (QAbstractButton, QComboBox, QDateEdit, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QInputDialog, QLabel,
                               QLineEdit, QMenu, QPushButton, QScrollArea, QVBoxLayout, QWidget)

from .. import empexport as X
from . import empdoc

# ------------------------------------------------------------------ الألوان (نهاري / ليلي)


def tokens(dark):
    try:
        from . import theme
        navy, navy2, gold = theme.PAL[0], theme.PAL[1], theme.PAL[2]
        mix = theme.mix
    except Exception:
        navy, navy2, gold = "#0B1430", "#1B2A5E", "#B8901F"
        mix = lambda a, b, t: a
    g1, g2 = mix(gold, "#FFE08A", 0.45), mix(gold, "#7A5A10", 0.15)
    if dark:
        return dict(dark=True, bg0=mix(navy2, "#000000", 0.05), bg1=mix(navy, "#000000", 0.35), panel0=mix(navy2, "#FFFFFF", 0.04), panel1=mix(navy, "#1B2A5E", 0.5),
                    border=mix(navy2, "#FFFFFF", 0.18), text="#E9EEFB", muted="#93A0C4", gold=g1, gold_d=g2, gold_ink="#1A1405",
                    row="rgba(255,255,255,0.03)", row_b="rgba(255,255,255,0.08)", open_bg="rgba(212,175,55,0.10)", open_b="rgba(212,175,55,0.45)",
                    field_bg=mix(navy, "#000000", 0.3), field_b="rgba(212,175,55,0.22)", chip="rgba(255,255,255,0.05)", chip_b="rgba(255,255,255,0.12)",
                    off="#3A4668", knob_off="#C7D0EA", knob_on=navy, box_off="#5C6A92", paper_bg=mix(navy, "#000000", 0.45),
                    pdf=("rgba(185,28,28,0.22)", "rgba(248,113,113,0.45)", "#FECACA"), img=("rgba(37,99,235,0.22)", "rgba(96,165,250,0.45)", "#BFDBFE"))
    return dict(dark=False, bg0="#F4F6FB", bg1="#EAEFF8", panel0="#FFFFFF", panel1="#FFFFFF", border="#DBE4F5", text=navy, muted="#5D6683",
                gold=mix(gold, "#FFFFFF", 0.05), gold_d=g2, gold_ink="#1A1405", row="#F8FAFF", row_b="#E4EAF6", open_bg="#FFF8E6", open_b=mix(gold, "#FFFFFF", 0.35),
                field_bg="#FFFDF7", field_b=mix(gold, "#FFFFFF", 0.65), chip="#F3F6FC", chip_b="#D5DEF0", off="#CBD5E1", knob_off="#FFFFFF", knob_on="#FFFFFF",
                box_off="#94A3B8", paper_bg="#E3E8F2", pdf=("#FEF2F2", "#FECACA", "#B91C1C"), img=("#EFF6FF", "#BFDBFE", "#1D4ED8"))


def qss(t):
    return """
QDialog#empexp {{ background: qlineargradient(x1:1,y1:0,x2:0,y2:1, stop:0 {bg0}, stop:1 {bg1}); }}
QWidget {{ font-family: Cairo; color: {text}; }}
QLabel {{ background: transparent; }}
QLabel#ttl {{ font-size: 24px; font-weight: 800; }}
QLabel#sub, QLabel#muted, QLabel#cnt {{ color: {muted}; font-size: 12.5px; }}
QLabel#h3 {{ color: {gold}; font-size: 15px; font-weight: 800; }}
QLabel#lbl {{ color: {muted}; font-size: 12px; }}
QFrame#panel {{ background: qlineargradient(x1:0,y1:0,x2:0,y2:1, stop:0 {panel0}, stop:1 {panel1}); border: 1px solid {border}; border-radius: 18px; }}
QFrame#emp {{ background: {chip}; border: 1px solid {chip_b}; border-radius: 14px; }}
QFrame#sec {{ background: {row}; border: 1px solid {row_b}; border-radius: 12px; }}
QFrame#sec[open="true"] {{ background: {open_bg}; border: 1px solid {open_b}; }}
QFrame#fields {{ background: {field_bg}; border: 1px solid {field_b}; border-radius: 12px; }}
QScrollArea, QScrollArea > QWidget > QWidget {{ background: transparent; border: none; }}
QPushButton {{ font-family: Cairo; }}
QPushButton#chip {{ background: {chip}; border: 1px solid {chip_b}; border-radius: 11px; padding: 5px 13px; font-size: 13px; color: {text}; }}
QPushButton#chip:checked {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {gold}, stop:1 {gold_d}); color: {gold_ink}; border: none; font-weight: 800; }}
QPushButton#chipadd {{ background: transparent; border: 1px dashed {gold}; border-radius: 11px; padding: 5px 13px; font-size: 13px; color: {gold}; }}
QPushButton#link {{ background: transparent; border: none; color: {gold}; font-size: 12px; padding: 2px 4px; }}
QPushButton#link:hover {{ text-decoration: underline; }}
QPushButton#seg {{ background: {chip}; border: 1px solid {chip_b}; border-radius: 12px; padding: 8px 4px; font-size: 13px; color: {text}; }}
QPushButton#seg:checked {{ border: 1.5px solid {gold}; color: {gold}; font-weight: 800; background: {open_bg}; }}
QPushButton#tool {{ background: {chip}; border: 1px solid {chip_b}; border-radius: 9px; padding: 3px 10px; font-size: 13px; color: {text}; min-width: 26px; }}
QPushButton#close {{ background: {chip}; border: 1px solid {chip_b}; border-radius: 12px; font-size: 18px; color: {muted}; }}
QPushButton#close:hover {{ color: #EF4444; }}
QPushButton#primary {{ background: qlineargradient(x1:0,y1:0,x2:1,y2:1, stop:0 {gold}, stop:1 {gold_d}); color: {gold_ink}; border: none; border-radius: 13px; padding: 11px; font-size: 16px; font-weight: 800; }}
QPushButton#primary:hover {{ border: 2px solid {gold}; }}
QPushButton#pdf {{ background: {pdf0}; border: 1px solid {pdf1}; color: {pdf2}; border-radius: 12px; padding: 9px; font-size: 14px; font-weight: 700; }}
QPushButton#img {{ background: {img0}; border: 1px solid {img1}; color: {img2}; border-radius: 12px; padding: 9px; font-size: 14px; font-weight: 700; }}
QPushButton#thumb {{ background: transparent; border: 2px solid transparent; border-radius: 4px; padding: 0; }}
QPushButton#thumb:checked {{ border: 2px solid {gold}; }}
QComboBox, QDateEdit, QLineEdit {{ background: {field_bg}; border: 1px solid {chip_b}; border-radius: 9px; padding: 4px 10px; font-size: 13px; color: {text}; min-height: 24px; }}
QComboBox QAbstractItemView {{ background: {panel0}; color: {text}; selection-background-color: {open_bg}; border: 1px solid {chip_b}; }}
QLabel#paper {{ background: {paper_bg}; border-radius: 12px; }}
QLabel#live {{ color: #22C55E; font-size: 12.5px; }}
QLabel#pg {{ background: {chip}; border-radius: 8px; padding: 3px 10px; color: {muted}; font-size: 12.5px; }}
QFrame#opt {{ border: none; border-bottom: 1px solid {row_b}; background: transparent; }}
QLabel#ico {{ background: {knob_on_bg}; border-radius: 9px; font-size: 15px; }}
QLabel#drag {{ color: {box_off}; font-size: 13px; }}
QScrollBar:vertical {{ background: transparent; width: 8px; }}
QScrollBar::handle:vertical {{ background: {chip_b}; border-radius: 4px; min-height: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line {{ height: 0; }}
""".format(pdf0=t["pdf"][0], pdf1=t["pdf"][1], pdf2=t["pdf"][2], img0=t["img"][0], img1=t["img"][1], img2=t["img"][2],
           knob_on_bg="#0B1430" if t["dark"] else "#EEF2FA", **{k: v for k, v in t.items() if isinstance(v, str)})


def _T(s):
    try:
        from .pages import T
        return T(s)
    except Exception:
        return s


# ------------------------------------------------------------------ عناصر مرسومة
class Switch(QAbstractButton):
    """مفتاح ذهبي (مفعّل) / رمادي (موقوف) — مرسوم بالكامل فما بيتأثر بستايل البرنامج العام."""
    def __init__(self, dlg, on=True, parent=None):
        super().__init__(parent); self.dlg = dlg; self.setCheckable(True); self.setChecked(on); self.setCursor(Qt.PointingHandCursor); self.setFixedSize(44, 24)

    def paintEvent(self, _):
        t = self.dlg.tok; p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); r = QRectF(0.5, 0.5, 43, 23)
        if not self.isEnabled():
            p.setOpacity(0.45)
        p.setPen(Qt.NoPen); p.setBrush(QColor(t["gold"] if self.isChecked() else t["off"])); p.drawRoundedRect(r, 12, 12)
        on = self.isChecked(); rtl = self.layoutDirection() == Qt.RightToLeft
        x = (3 if rtl else 23) if on else (23 if rtl else 3)
        p.setBrush(QColor(t["knob_on"] if on else t["knob_off"])); p.drawEllipse(QRectF(x, 3, 18, 18)); p.end()


class Check(QAbstractButton):
    def __init__(self, dlg, text, on=True, parent=None):
        super().__init__(parent); self.dlg = dlg; self.setText(text); self.setCheckable(True); self.setChecked(on); self.setCursor(Qt.PointingHandCursor)
        f = QFont("Cairo"); f.setPixelSize(13); self.setFont(f); self.setMinimumHeight(24)

    def sizeHint(self):
        return QSize(self.fontMetrics().horizontalAdvance(self.text()) + 30, 24)

    def minimumSizeHint(self):
        return QSize(70, 24)

    def paintEvent(self, _):
        t = self.dlg.tok; p = QPainter(self); p.setRenderHint(QPainter.Antialiasing)
        rtl = self.layoutDirection() == Qt.RightToLeft; bx = self.width() - 18 if rtl else 1
        box = QRectF(bx, 4, 17, 17)
        if self.isChecked():
            p.setPen(Qt.NoPen); p.setBrush(QColor(t["gold"])); p.drawRoundedRect(box, 5, 5)
            p.setPen(QPen(QColor(t["gold_ink"]), 2.2, Qt.SolidLine, Qt.RoundCap, Qt.RoundJoin))
            p.drawPolyline([QPointF(bx + 4, 12.5), QPointF(bx + 7.5, 16), QPointF(bx + 13, 8.5)])
        else:
            p.setPen(QPen(QColor(t["box_off"]), 1.5)); p.setBrush(Qt.NoBrush); p.drawRoundedRect(box.adjusted(0.5, 0.5, -0.5, -0.5), 5, 5)
        p.setPen(QColor(t["text"] if self.isChecked() else t["muted"])); p.setFont(self.font())
        tr = QRectF(0, 0, self.width() - 26, self.height()) if rtl else QRectF(26, 0, self.width() - 26, self.height())
        p.drawText(tr, (Qt.AlignRight if rtl else Qt.AlignLeft) | Qt.AlignVCenter, self.text()); p.end()


# ------------------------------------------------------------------ سطر قسم
class SectionRow(QFrame):
    changed = Signal()

    def __init__(self, dlg, key):
        super().__init__(); self.dlg, self.key = dlg, key; self.setObjectName("sec"); self.setProperty("open", False)
        _k, title, icon, kind, _f, _p, _d = X.SEC[key]
        self.v = QVBoxLayout(self); self.v.setContentsMargins(10, 7, 10, 7); self.v.setSpacing(6)
        h = QHBoxLayout(); h.setSpacing(9)
        self.drag = QLabel("⋮⋮"); self.drag.setObjectName("drag"); self.drag.setCursor(Qt.SizeVerCursor); self.drag.setToolTip(_T("اسحب لتغيير الترتيب"))
        self.drag.mousePressEvent = self._press; self.drag.mouseMoveEvent = self._move; self.drag.mouseReleaseEvent = self._release
        ic = QLabel(); ic.setPixmap(__import__("zkdesk.gui.design2", fromlist=["pix"]).pix(icon, 16, "#8A6A12")); ic.setObjectName("ico"); ic.setFixedSize(30, 30); ic.setAlignment(Qt.AlignCenter)
        self.title = QLabel(_T(title)); f = self.title.font(); f.setPixelSize(15); f.setBold(True); self.title.setFont(f)
        self.title.setCursor(Qt.PointingHandCursor); self.title.mousePressEvent = lambda e: self.toggle_open()
        self.cnt = QLabel(); self.cnt.setObjectName("cnt")
        self.arrow = QPushButton("◂"); self.arrow.setObjectName("link"); self.arrow.setFixedWidth(22); self.arrow.clicked.connect(self.toggle_open)
        self.sw = Switch(dlg, dlg.cfg["on"][key]); self.sw.toggled.connect(self._sw)
        for w in (self.drag, ic, self.title):
            h.addWidget(w)
        h.addStretch(1); h.addWidget(self.cnt); h.addWidget(self.arrow); h.addWidget(self.sw)
        self.v.addLayout(h)
        self.box = QFrame(); self.box.setObjectName("fields"); g = QGridLayout(self.box); g.setContentsMargins(12, 10, 12, 8); g.setHorizontalSpacing(10); g.setVerticalSpacing(5)
        self.checks = {}
        fl = X.field_list(key, dlg.can)
        for i, (fk, lbl, *_r) in enumerate(fl):
            c = Check(dlg, _T(lbl), dlg.cfg["fields"][key].get(fk, False)); c.toggled.connect(lambda on, k=fk: self._field(k, on))
            self.checks[fk] = c; g.addWidget(c, i // 3, i % 3)
        acts = QHBoxLayout(); acts.setSpacing(12)
        for txt, fn in (("تحديد الكل", lambda: self._all(True)), ("إلغاء الكل", lambda: self._all(False))):
            b = QPushButton(_T(txt)); b.setObjectName("link"); b.setCursor(Qt.PointingHandCursor); b.clicked.connect(fn); acts.addWidget(b)
        if any(f[0] in X.MASK for f in fl):
            self.mask_btn = QPushButton(); self.mask_btn.setObjectName("link"); self.mask_btn.setCursor(Qt.PointingHandCursor); self.mask_btn.clicked.connect(self._mask); acts.addWidget(self.mask_btn)
        acts.addStretch(1)
        g.addLayout(acts, (len(fl) + 2) // 3, 0, 1, 3)
        self.box.hide(); self.v.addWidget(self.box)
        self.refresh()

    def refresh(self):
        n, tot = X.counts(self.dlg.cfg, self.key, self.dlg.can)
        self.cnt.setText(_T("%d/%d حقل") % (n, tot))
        on = self.dlg.cfg["on"][self.key]
        self.title.setEnabled(on); self.cnt.setEnabled(on)
        self.setGraphicsEffect(None)
        if not on:
            from PySide6.QtWidgets import QGraphicsOpacityEffect
            ef = QGraphicsOpacityEffect(self); ef.setOpacity(0.55); self.setGraphicsEffect(ef)
        if hasattr(self, "mask_btn"):
            self.mask_btn.setText(_T("إخفاء جزئي: %s") % (_T("مفعّل") if self.dlg.cfg.get("mask_ids") else _T("موقوف")))

    def toggle_open(self):
        o = not self.box.isVisible(); self.box.setVisible(o); self.arrow.setText("▾" if o else "◂")
        self.setProperty("open", o); self.style().unpolish(self); self.style().polish(self)

    def _sw(self, on):
        self.dlg.cfg["on"][self.key] = on; self.dlg.touched(); self.refresh()

    def _field(self, k, on):
        self.dlg.cfg["fields"][self.key][k] = on
        if on and not self.dlg.cfg["on"][self.key]:
            self.sw.setChecked(True)
        self.dlg.touched(); self.refresh()

    def _all(self, on):
        for k, c in self.checks.items():
            c.blockSignals(True); c.setChecked(on); c.blockSignals(False); self.dlg.cfg["fields"][self.key][k] = on
        self.dlg.touched(); self.refresh()

    def _mask(self):
        self.dlg.set_opt("mask_ids", 0 if self.dlg.cfg.get("mask_ids") else 1)

    def sync(self):
        self.sw.blockSignals(True); self.sw.setChecked(self.dlg.cfg["on"][self.key]); self.sw.blockSignals(False)
        for k, c in self.checks.items():
            c.blockSignals(True); c.setChecked(bool(self.dlg.cfg["fields"][self.key].get(k))); c.blockSignals(False)
        self.refresh()

    # السحب لتغيير الترتيب
    def _press(self, e):
        self._dragging = True

    def _move(self, e):
        if getattr(self, "_dragging", False):
            self.dlg.drag_to(self, self.mapTo(self.dlg.sec_host, e.position().toPoint()).y())

    def _release(self, e):
        if getattr(self, "_dragging", False):
            self._dragging = False; self.dlg.drag_done()


# ------------------------------------------------------------------ النافذة
class EmpExportDialog(QDialog):
    def __init__(self, parent, repo, emps, can, user=""):
        super().__init__(parent)
        self.repo, self.can, self.user = repo, can, user or ""
        self.emps = [e for e in (emps or []) if e]
        self.idx = 0; self._cache = {}; self.cur_page = 0; self.zoom = 0
        self.cfg = X.load_cfg(repo, self.user)
        if not empdoc.can_encrypt():
            self.cfg["password"] = 0
        try:
            from . import theme
            self._dark = bool(theme.DARK)
        except Exception:
            self._dark = False
        self.tok = tokens(self._dark)
        self.setObjectName("empexp"); self.setProperty("royal_fixed", True)
        self.setWindowTitle(_T("تصدير ملف الموظف الكامل"))
        self.setLayoutDirection(Qt.RightToLeft)
        try:
            from .pages import fit_window
            fit_window(self, 1500, 940, margin=30, min_w=1100, min_h=700)
        except Exception:
            self.resize(1500, 940)
        self._build()
        self.setMinimumSize(1180, 680)
        self.setStyleSheet(qss(self.tok))
        self._timer = QTimer(self); self._timer.setSingleShot(True); self._timer.setInterval(140); self._timer.timeout.connect(self.render)
        self._mode = QTimer(self); self._mode.setInterval(2000); self._mode.timeout.connect(self._check_mode); self._mode.start()
        self.render()

    # ---------------------------------------------------------- البناء
    def _build(self):
        v = QVBoxLayout(self); v.setContentsMargins(22, 16, 22, 16); v.setSpacing(12)
        top = QHBoxLayout(); top.setSpacing(12)
        tv = QVBoxLayout(); tv.setSpacing(0)
        t = QLabel(); t.setObjectName("ttl"); t.setText("%s <span style='color:%s'>%s</span>" % (_T("تصدير"), self.tok["gold"], _T("ملف الموظف الكامل"))); self._ttl = t
        tv.addWidget(t)
        s = QLabel(_T("تحكّم بكل قسم وكل حقل، ما تخفيه هنا لا يظهر في PDF ولا الطباعة ولا الصورة")); s.setObjectName("sub"); tv.addWidget(s)
        top.addLayout(tv, 1)
        emp = QFrame(); emp.setObjectName("emp"); eh = QHBoxLayout(emp); eh.setContentsMargins(10, 6, 12, 6); eh.setSpacing(10)
        self.av = QLabel(); self.av.setFixedSize(42, 42); eh.addWidget(self.av)
        ev = QVBoxLayout(); ev.setSpacing(0); self.e_name = QLabel(); f = self.e_name.font(); f.setPixelSize(15); f.setBold(True); self.e_name.setFont(f)
        self.e_sub = QLabel(); self.e_sub.setObjectName("muted"); ev.addWidget(self.e_name); ev.addWidget(self.e_sub); eh.addLayout(ev)
        if len(self.emps) > 1:
            self.e_pick = QComboBox(); self.e_pick.setMinimumWidth(170)
            for e in self.emps:
                self.e_pick.addItem("%s · %s" % (e.get("code", ""), e.get("name", "")))
            self.e_pick.currentIndexChanged.connect(self._pick); eh.addWidget(self.e_pick)
        top.addWidget(emp)
        x = QPushButton("✕"); x.setObjectName("close"); x.setFixedSize(42, 42); x.setCursor(Qt.PointingHandCursor); x.clicked.connect(self.reject); top.addWidget(x)
        v.addLayout(top)

        body = QHBoxLayout(); body.setSpacing(16)
        secp, pvp, outp = self._build_sections(), self._build_preview(), self._build_output()
        secp.setMinimumWidth(440); pvp.setMinimumWidth(380); outp.setMinimumWidth(290); outp.setMaximumWidth(360)
        body.addWidget(secp, 34); body.addWidget(pvp, 46); body.addWidget(outp, 22)
        v.addLayout(body, 1)
        self._emp_header()

    def _panel(self, title, note=""):
        fr = QFrame(); fr.setObjectName("panel"); lv = QVBoxLayout(fr); lv.setContentsMargins(16, 14, 16, 14); lv.setSpacing(10)
        h = QHBoxLayout(); lab = QLabel(title); lab.setObjectName("h3"); h.addWidget(lab); h.addStretch(1)
        if note:
            n = QLabel(note); n.setObjectName("muted"); h.addWidget(n)
        lv.addLayout(h); return fr, lv, h

    def _build_sections(self):
        fr, lv, _h = self._panel("① " + _T("الأقسام والحقول"), _T("اسحب ⋮⋮ لتغيير الترتيب"))
        self.tpl_row = QGridLayout(); self.tpl_row.setHorizontalSpacing(7); self.tpl_row.setVerticalSpacing(6); lv.addLayout(self.tpl_row); self._fill_templates()
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.sec_host = QWidget(); self.sec_lay = QVBoxLayout(self.sec_host); self.sec_lay.setContentsMargins(10, 0, 10, 0); self.sec_lay.setSpacing(6)
        self.rows = {}
        for k in self.cfg["order"]:
            if X.allowed(self.can, k):
                self.rows[k] = SectionRow(self, k); self.sec_lay.addWidget(self.rows[k])
        self.sec_lay.addStretch(1); sc.setWidget(self.sec_host); lv.addWidget(sc, 1)
        first = next(iter(self.rows.values()), None)
        if first:
            first.toggle_open()
        return fr

    def _fill_templates(self):
        while self.tpl_row.count():
            it = self.tpl_row.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()
        self.tpl_btns = {}
        items = [(k, ("★ " if k == "full" else "") + _T(n)) for k, n in X.PRESETS] + [("u:" + n, n) for n in X.user_templates(self.repo, self.user)]
        for k, n in items:
            b = QPushButton(n); b.setObjectName("chip"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor); b.setChecked(self.cfg.get("preset") == k)
            b.clicked.connect(lambda _=False, key=k: self.apply_template(key))
            if k.startswith("u:"):
                b.setContextMenuPolicy(Qt.CustomContextMenu); b.customContextMenuRequested.connect(lambda _p, key=k, w=b: self._tpl_menu(key, w))
                b.setToolTip(_T("زر يمين للحذف"))
            self.tpl_btns[k] = b
        add = QPushButton("+ " + _T("حفظ كقالب")); add.setObjectName("chipadd"); add.setCursor(Qt.PointingHandCursor); add.clicked.connect(self.save_template)
        for i, w in enumerate(list(self.tpl_btns.values()) + [add]):          # 3 بكل سطر — ما بينقصّ اسم القالب على 1366
            w.setMinimumWidth(0); self.tpl_row.addWidget(w, i // 3, i % 3)

    def _build_preview(self):
        fr, lv, h = self._panel("② " + _T("معاينة حية"))
        self.pg_lbl = QLabel(); self.pg_lbl.setObjectName("pg"); h.insertWidget(1, self.pg_lbl)
        live = QLabel("● " + _T("تتحدث فوراً")); live.setObjectName("live"); h.insertWidget(2, live)
        for txt, fn, tip in (("−", lambda: self._zoom(-1), "تصغير"), ("+", lambda: self._zoom(1), "تكبير"), ("⛶", lambda: self._zoom(0), "ملء العرض")):
            b = QPushButton(txt); b.setObjectName("tool"); b.setCursor(Qt.PointingHandCursor); b.setToolTip(_T(tip)); b.clicked.connect(fn); h.addWidget(b)
        self.zoom_lbl = QLabel(); self.zoom_lbl.setObjectName("pg"); h.insertWidget(h.count() - 2, self.zoom_lbl)
        self.pv_scroll = QScrollArea(); self.pv_scroll.setWidgetResizable(True); self.pv_scroll.setFrameShape(QFrame.NoFrame)
        self.paper = QLabel(); self.paper.setObjectName("paper"); self.paper.setAlignment(Qt.AlignHCenter | Qt.AlignTop); self.paper.setMargin(14)
        self.pv_scroll.setWidget(self.paper); lv.addWidget(self.pv_scroll, 1)
        self.thumbs = QHBoxLayout(); self.thumbs.setSpacing(8); th = QHBoxLayout(); th.addStretch(1); th.addLayout(self.thumbs); th.addStretch(1); lv.addLayout(th)
        return fr

    def _seg(self, opts, key, icons=None):
        row = QHBoxLayout(); row.setSpacing(6); btns = {}
        for i, (val, txt) in enumerate(opts):
            b = QPushButton(((icons[i] + "\n") if icons else "") + _T(txt)); b.setObjectName("seg"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.setChecked(self.cfg.get(key) == val); b.clicked.connect(lambda _=False, v=val: self.set_opt(key, v)); btns[val] = b; row.addWidget(b)
        return row, btns

    def _opt(self, lv, text, key, enabled=True, tip=""):
        fr = QFrame(); fr.setObjectName("opt"); h = QHBoxLayout(fr); h.setContentsMargins(0, 4, 0, 4)
        lab = QLabel(_T(text)); f = lab.font(); f.setPixelSize(13); lab.setFont(f); h.addWidget(lab, 1)
        sw = Switch(self, bool(self.cfg.get(key))); sw.setEnabled(enabled); sw.toggled.connect(lambda on, k=key: self.set_opt(k, 1 if on else 0))
        if tip:
            fr.setToolTip(_T(tip))
        h.addWidget(sw); lv.addWidget(fr); self.opt_sw[key] = sw

    def _combo_opt(self, lv, text, key, items):
        fr = QFrame(); fr.setObjectName("opt"); h = QHBoxLayout(fr); h.setContentsMargins(0, 3, 0, 3)
        lab = QLabel(_T(text)); f = lab.font(); f.setPixelSize(13); lab.setFont(f); h.addWidget(lab, 1)
        cb = QComboBox()
        for val, txt in items:
            cb.addItem(_T(txt), val)
        i = cb.findData(self.cfg.get(key)); cb.setCurrentIndex(max(i, 0))
        cb.currentIndexChanged.connect(lambda _i, c=cb, k=key: self.set_opt(k, c.currentData()))
        h.addWidget(cb); lv.addWidget(fr); self.opt_cb[key] = cb

    def _build_output(self):
        fr, lv, _h = self._panel("③ " + _T("الإخراج"))
        self.opt_sw, self.opt_cb = {}, {}
        sc = QScrollArea(); sc.setWidgetResizable(True); sc.setFrameShape(QFrame.NoFrame); sc.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        host = QWidget(); ov = QVBoxLayout(host); ov.setContentsMargins(0, 0, 4, 0); ov.setSpacing(6)
        l1 = QLabel(_T("الصيغة")); l1.setObjectName("lbl"); ov.addWidget(l1)
        row, self.fmt_btns = self._seg((("pdf", "PDF"), ("print", "طباعة"), ("image", "صورة")), "fmt"); ov.addLayout(row)
        l2 = QLabel(_T("فترة الدوام والرواتب")); l2.setObjectName("lbl"); ov.addWidget(l2)
        self.rng = QComboBox()
        for k, n in X.RANGES:
            self.rng.addItem(_T(n), k)
        self.rng.setCurrentIndex(max(self.rng.findData(self.cfg.get("range", "30")), 0)); self.rng.currentIndexChanged.connect(self._range); ov.addWidget(self.rng)
        dr = QHBoxLayout(); a, b = X.period(self.cfg)
        self.d_a, self.d_b = QDateEdit(), QDateEdit()
        for w, d in ((self.d_a, a), (self.d_b, b)):
            w.setCalendarPopup(True); w.setDisplayFormat("yyyy-MM-dd"); w.setDate(QDate(d.year, d.month, d.day)); w.setLayoutDirection(Qt.LeftToRight)
            w.dateChanged.connect(self._custom_dates); dr.addWidget(w)
        self.d_row = QWidget(); self.d_row.setLayout(dr); dr.setContentsMargins(0, 0, 0, 0); ov.addWidget(self.d_row)
        self.rng_lbl = QLabel(); self.rng_lbl.setObjectName("muted"); self.rng_lbl.setLayoutDirection(Qt.LeftToRight); ov.addWidget(self.rng_lbl)
        l3 = QLabel(_T("الخصوصية")); l3.setObjectName("lbl"); ov.addWidget(l3)
        self._opt(ov, "إخفاء جزئي للهوية والحساب", "mask_ids")
        self._opt(ov, "إخفاء كل المبالغ", "hide_money")
        self._opt(ov, "علامة مائية «سري»", "watermark")
        enc = empdoc.can_encrypt()
        self._opt(ov, "قفل PDF بكلمة مرور", "password", enc, "" if enc else "يحتاج مكتبة pypdf في نسخة البرنامج")
        l4 = QLabel(_T("الشكل")); l4.setObjectName("lbl"); ov.addWidget(l4)
        self._opt(ov, "الصورة الشخصية والشعار", "photo")
        self._opt(ov, "رمز QR للتحقق", "qr")
        self._opt(ov, "ختم «معتمد»", "stamp")
        self._combo_opt(ov, "ألوان / أبيض وأسود", "color", ((1, "ألوان"), (0, "أبيض وأسود")))
        self._combo_opt(ov, "حجم الورق", "paper", (("A4", "A4"), ("A5", "A5"), ("Letter", "Letter")))
        self._combo_opt(ov, "الاتجاه", "orient", (("portrait", "عمودي"), ("landscape", "أفقي")))
        self._combo_opt(ov, "اللغة", "lang", (("ar", "عربي"), ("en", "English")))
        ov.addStretch(1); sc.setWidget(host); lv.addWidget(sc, 1)
        self.go = QPushButton(); self.go.setObjectName("primary"); self.go.setCursor(Qt.PointingHandCursor); self.go.clicked.connect(lambda: self.export(self.cfg["fmt"]))
        lv.addWidget(self.go)
        b2 = QHBoxLayout(); b2.setSpacing(8)
        self.alt1 = QPushButton(); self.alt1.setCursor(Qt.PointingHandCursor); self.alt2 = QPushButton(); self.alt2.setCursor(Qt.PointingHandCursor)
        self.alt1.clicked.connect(lambda: self.export(self.alt1.property("fmt"))); self.alt2.clicked.connect(lambda: self.export(self.alt2.property("fmt")))
        b2.addWidget(self.alt1); b2.addWidget(self.alt2); lv.addLayout(b2)
        note = QLabel(_T("يُحفظ اختيارك تلقائياً لهذا المستخدم")); note.setObjectName("muted"); note.setAlignment(Qt.AlignCenter); lv.addWidget(note)
        self._range_ui(); self._buttons()
        fr.setMinimumWidth(300)
        return fr

    # ---------------------------------------------------------- الحالة
    def _buttons(self):
        names = {"pdf": (_T("حفظ PDF"), "pdf"), "print": (_T("طباعة"), "pdf"), "image": (_T("حفظ كصورة"), "img")}
        f = self.cfg.get("fmt", "pdf"); others = [k for k in ("pdf", "print", "image") if k != f]
        self.go.setText(names[f][0])
        for b, k in ((self.alt1, others[0]), (self.alt2, others[1])):
            b.setText(names[k][0]); b.setProperty("fmt", k); b.setObjectName("img" if k == "image" else "pdf"); b.style().unpolish(b); b.style().polish(b)
        for k, b in self.fmt_btns.items():
            b.setChecked(k == f)

    def _range_ui(self):
        custom = self.cfg.get("range") == "custom"; self.d_row.setVisible(custom)
        a, b = X.period(self.cfg); self.rng_lbl.setText("%s → %s" % (a.isoformat(), b.isoformat()))

    def _range(self):
        self.cfg["range"] = self.rng.currentData()
        if self.cfg["range"] == "custom":
            self._custom_dates(); return
        self._range_ui(); self.touched()

    def _custom_dates(self, *_):
        self.cfg["a"] = self.d_a.date().toString("yyyy-MM-dd"); self.cfg["b"] = self.d_b.date().toString("yyyy-MM-dd")
        self._range_ui(); self.touched()

    def set_opt(self, key, val):
        if key == "password" and val and not empdoc.can_encrypt():
            val = 0
        self.cfg[key] = val
        sw = self.opt_sw.get(key)
        if sw is not None and sw.isChecked() != bool(val):
            sw.blockSignals(True); sw.setChecked(bool(val)); sw.blockSignals(False); sw.update()
        if key == "fmt":
            self._buttons()
        if key == "mask_ids":
            for r in self.rows.values():
                r.refresh()
        self.touched(render=key != "fmt" and key != "password")

    def touched(self, render=True):
        self.cfg["preset"] = self.cfg.get("preset") if getattr(self, "_applying", False) else "custom"
        for k, b in getattr(self, "tpl_btns", {}).items():
            b.setChecked(k == self.cfg.get("preset"))
        if render:
            self._timer.start()

    def apply_template(self, key):
        if key.startswith("u:"):
            c = X.user_templates(self.repo, self.user).get(key[2:])
            if c is None:
                return
        else:
            c = X.preset(key)
        keep = {k: self.cfg.get(k) for k in ("fmt", "range", "a", "b", "paper", "orient", "lang", "color", "password")}
        self.cfg = copy.deepcopy(c); self.cfg.update({k: v for k, v in keep.items() if v is not None}); self.cfg["preset"] = key
        self._applying = True
        try:
            self._resort()
            for r in self.rows.values():
                r.sync()
            for k, sw in self.opt_sw.items():
                sw.blockSignals(True); sw.setChecked(bool(self.cfg.get(k))); sw.blockSignals(False); sw.update()
            self.touched()
        finally:
            self._applying = False

    def save_template(self):
        name, ok = QInputDialog.getText(self, _T("حفظ كقالب"), _T("اسم القالب (مثل: للسفارة):"))
        if not ok or not name.strip():
            return
        try:
            X.save_template(self.repo, self.user, name, self.cfg)
        except ValueError as e:
            return self._say(str(e), True)
        self.cfg["preset"] = "u:" + name.strip()[:40]; self._fill_templates(); self.touched(render=False)

    def _tpl_menu(self, key, w):
        m = QMenu(self); a = m.addAction(_T("حذف القالب"))
        if m.exec(w.mapToGlobal(w.rect().bottomLeft())) is a:
            X.delete_template(self.repo, self.user, key[2:])
            if self.cfg.get("preset") == key:
                self.cfg["preset"] = "custom"
            self._fill_templates()

    # ---------------------------------------------------------- ترتيب الأقسام
    def _resort(self):
        for k in self.cfg["order"]:
            r = self.rows.get(k)
            if r is not None:
                self.sec_lay.removeWidget(r)
        pos = 0
        for k in self.cfg["order"]:
            r = self.rows.get(k)
            if r is not None:
                self.sec_lay.insertWidget(pos, r); pos += 1

    def drag_to(self, row, y):
        ks = [k for k in self.cfg["order"] if k in self.rows]
        target = len(ks) - 1
        for i, k in enumerate(ks):
            g = self.rows[k].geometry()
            if y < g.center().y():
                target = i; break
        cur = ks.index(row.key)
        if target != cur:
            ks.insert(target, ks.pop(cur))
            rest = [k for k in self.cfg["order"] if k not in self.rows]
            self.cfg["order"] = ks + rest; self._resort()

    def drag_done(self):
        self.touched()

    # ---------------------------------------------------------- المعاينة
    def _emp(self):
        return self.emps[self.idx] if self.emps else None

    def _pick(self, i):
        self.idx = max(0, i); self._emp_header(); self.cur_page = 0; self.render()

    def _emp_header(self):
        e = self._emp()
        if not e:
            return
        self.e_name.setText(e.get("name", "")); dep = ""
        try:
            dep = next((d["name_ar"] for d in self.repo.departments() if d["id"] == e.get("dept_id")), "")
        except Exception:
            pass
        n = len(self.emps)
        self.e_sub.setText(" · ".join(x for x in (str(e.get("code", "")), dep, e.get("job_title") or "", (_T("%d موظفين") % n) if n > 1 else "") if x))
        pm = QPixmap(84, 84); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing)
        p.setPen(QPen(QColor(self.tok["gold"]), 4)); p.setBrush(QColor("#1B2A5E")); p.drawEllipse(QRectF(3, 3, 78, 78))
        parts = [x for x in str(e.get("name", "")).split() if x]; ini = "".join(x[0] for x in (parts[:1] + parts[-1:] if len(parts) > 1 else parts))
        f = QFont("Cairo"); f.setPixelSize(30); f.setBold(True); p.setFont(f); p.setPen(QColor("#F3D77A")); p.drawText(QRectF(0, 0, 84, 84), Qt.AlignCenter, ini); p.end()
        pm.setDevicePixelRatio(2); self.av.setPixmap(pm)

    def data_for(self, e):
        a, b = X.period(self.cfg)
        k = (e.get("id"), a, b)
        d = self._cache.get(k)
        if d is None:
            full = self.repo.employee(e["id"]) or e
            d = self._cache[k] = X.collect(self.repo, full, a, b, self.can)
        return d

    def built_for(self, e, issued=None):
        from . import pdf
        try:
            c = pdf.company()
        except Exception:
            c = {}
        c = dict(c or {}); c["footer"] = "IT-OSAMA ZIDAN · AUREX HR PRO"
        if not self.cfg.get("photo", 1):
            c["logo"] = ""
        return empdoc.build(self.data_for(e), self.cfg, self.can, issued or datetime.now(), self.user, c)

    def render(self):
        e = self._emp()
        if not e:
            return
        from PySide6.QtWidgets import QApplication
        QApplication.setOverrideCursor(Qt.WaitCursor)
        try:
            self._built = self.built_for(e)
        finally:
            QApplication.restoreOverrideCursor()
        self.cur_page = min(self.cur_page, self._built.n - 1)
        self._show_page(); self._fill_thumbs()

    def _scale(self):
        w = self._built.size.width(); avail = max(300, self.pv_scroll.viewport().width() - 40)
        fit = avail / w
        return fit if self.zoom == 0 else max(0.3, min(2.5, fit * (1 + 0.2 * self.zoom)))

    def _show_page(self):
        b = self._built; sc = self._scale(); dpr = self.devicePixelRatioF() or 1.0
        img = empdoc.page_image(b, self.cur_page, sc * dpr); pm = QPixmap.fromImage(img); pm.setDevicePixelRatio(dpr)
        self.paper.setPixmap(pm)
        self.pg_lbl.setText(_T("صفحة %d من %d") % (self.cur_page + 1, b.n)); self.zoom_lbl.setText("%d%%" % round(sc * 100 / max(0.01, self._scale_fit())))

    def _scale_fit(self):
        return max(300, self.pv_scroll.viewport().width() - 40) / self._built.size.width()

    def _fill_thumbs(self):
        while self.thumbs.count():
            it = self.thumbs.takeAt(0)
            if it.widget():
                it.widget().hide(); it.widget().deleteLater()
        for i in range(self._built.n):
            img = empdoc.page_image(self._built, i, 0.09)
            b = QPushButton(); b.setObjectName("thumb"); b.setCheckable(True); b.setChecked(i == self.cur_page); b.setCursor(Qt.PointingHandCursor)
            b.setIcon(QIcon(QPixmap.fromImage(img))); b.setIconSize(img.size()); b.setFixedSize(img.width() + 6, img.height() + 6)
            b.clicked.connect(lambda _=False, k=i: self._goto(k)); self.thumbs.addWidget(b)

    def _goto(self, i):
        self.cur_page = i; self._show_page()
        for k in range(self.thumbs.count()):
            w = self.thumbs.itemAt(k).widget()
            if w:
                w.setChecked(k == i)

    def _zoom(self, d):
        self.zoom = 0 if d == 0 else max(-3, min(6, self.zoom + d)); self._show_page()

    def resizeEvent(self, e):
        super().resizeEvent(e)
        if hasattr(self, "_built"):
            QTimer.singleShot(0, self._show_page)

    # ---------------------------------------------------------- الوضع النهاري/الليلي
    def _check_mode(self):
        try:
            from . import theme
            dark = bool(theme.DARK)
        except Exception:
            return
        if dark != self._dark:
            self._dark = dark; self.tok = tokens(dark); self.setStyleSheet(qss(self.tok))
            self._ttl.setText("%s <span style='color:%s'>%s</span>" % (_T("تصدير"), self.tok["gold"], _T("ملف الموظف الكامل")))
            self._emp_header()
            for w in self.findChildren(QAbstractButton):
                w.update()

    # ---------------------------------------------------------- الإخراج
    def _say(self, text, err=False):
        try:
            from .pages import say
            say(self, text, err)
        except Exception:
            pass

    def _safe(self, s):
        import re
        return re.sub(r"[^\w؀-ۿ .-]+", "_", str(s)).strip() or "employee"

    def _log(self, what):
        try:
            self.repo.audit(self.user, what)
        except Exception:
            pass

    def export(self, fmt):
        if not self.emps:
            return
        X.save_cfg(self.repo, self.user, self.cfg)
        issued = datetime.now()
        try:
            from PySide6.QtWidgets import QApplication
            if fmt == "pdf":
                one = self.emps[0]
                name = "ملف_الموظف_%s.pdf" % self._safe(one.get("code")) if len(self.emps) == 1 else "ملفات_الموظفين_%d.pdf" % len(self.emps)
                path, _ = QFileDialog.getSaveFileName(self, _T("حفظ PDF"), name, "PDF (*.pdf)")
                if not path:
                    return
                if not path.lower().endswith(".pdf"):
                    path += ".pdf"
                pw = ""
                if self.cfg.get("password") and empdoc.can_encrypt():
                    pw, ok = QInputDialog.getText(self, _T("قفل PDF"), _T("كلمة مرور الملف (4 أحرف على الأقل):"), QLineEdit.Password)
                    if not ok:
                        return
                    if len(pw) < 4:
                        return self._say("كلمة المرور قصيرة: 4 أحرف على الأقل", True)
                    pw2, ok = QInputDialog.getText(self, _T("قفل PDF"), _T("أعد كتابة كلمة المرور:"), QLineEdit.Password)
                    if not ok or pw2 != pw:
                        return self._say("كلمتا المرور غير متطابقتين", True)
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                    empdoc.write_pdf(path, [self.built_for(e, issued) for e in self.emps], pw)
                finally:
                    QApplication.restoreOverrideCursor()
                self._log("تصدير ملف الموظف PDF: %s" % "، ".join(str(e.get("code")) for e in self.emps)[:200])
                self._done(path)
            elif fmt == "print":
                from PySide6.QtPrintSupport import QPrintDialog, QPrinter
                pr = QPrinter(QPrinter.HighResolution)
                try:
                    from .pages import pick_printer
                    pick_printer(pr)
                except Exception:
                    pass
                if not self.cfg.get("color", 1):
                    pr.setColorMode(QPrinter.GrayScale)
                if QPrintDialog(pr, self).exec() != QDialog.Accepted:
                    return
                QApplication.setOverrideCursor(Qt.WaitCursor)
                try:
                    empdoc.print_to(pr, [self.built_for(e, issued) for e in self.emps])
                finally:
                    QApplication.restoreOverrideCursor()
                self._log("طباعة ملف الموظف: %s" % "، ".join(str(e.get("code")) for e in self.emps)[:200])
            elif fmt == "image":
                if len(self.emps) == 1:
                    e = self.emps[0]
                    path, _ = QFileDialog.getSaveFileName(self, _T("حفظ كصورة"), "ملف_الموظف_%s.png" % self._safe(e.get("code")), "PNG (*.png);;JPEG (*.jpg)")
                    if not path:
                        return
                    if not path.lower().endswith((".png", ".jpg", ".jpeg")):
                        path += ".png"
                    QApplication.setOverrideCursor(Qt.WaitCursor)
                    try:
                        ok = empdoc.stacked_image(self.built_for(e, issued), 2.0).save(path)
                    finally:
                        QApplication.restoreOverrideCursor()
                    if not ok:
                        return self._say("تعذّر حفظ الصورة", True)
                    self._done(path)
                else:
                    folder = QFileDialog.getExistingDirectory(self, _T("اختر مجلد حفظ الصور"))
                    if not folder:
                        return
                    import os
                    QApplication.setOverrideCursor(Qt.WaitCursor)
                    try:
                        for e in self.emps:
                            empdoc.stacked_image(self.built_for(e, issued), 2.0).save(os.path.join(folder, "ملف_الموظف_%s.png" % self._safe(e.get("code"))))
                    finally:
                        QApplication.restoreOverrideCursor()
                    self._done(folder)
                self._log("حفظ ملف الموظف كصورة: %s" % "، ".join(str(e.get("code")) for e in self.emps)[:200])
        except Exception as ex:
            self._say("تعذّر التصدير:\n%s" % ex, True)

    def _done(self, path):
        self._say(_T("تم الحفظ:") + "\n" + path)

    def done(self, r):
        try:
            X.save_cfg(self.repo, self.user, self.cfg)
        except Exception:
            pass
        super().done(r)


def open_export(parent, repo, emps, can, user=""):
    """نقطة الدخول من بطاقة الموظف وقائمة الموظفين."""
    if not emps:
        return
    if not (can("export") and can("employees")):
        try:
            from .pages import say
            say(parent, "ليس لديك صلاحية التصدير", True)
        except Exception:
            pass
        return
    EmpExportDialog(parent, repo, list(emps), can, user).exec()
