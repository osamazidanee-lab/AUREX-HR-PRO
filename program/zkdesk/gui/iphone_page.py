# -*- coding: utf-8 -*-
"""100.54.0: صفحة «تطبيق الآيفون» — تشغيل تطبيق المدير على الآيفون من Safari: الإعداد بخطوة واحدة، رمز الربط، والأجهزة."""
from datetime import datetime

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QCheckBox, QComboBox, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPlainTextEdit, QSpinBox,
                               QTableWidgetItem, QVBoxLayout, QWidget)

from .. import iphone
from ..i18n import T, get_lang
from . import glassui
from .pages import Page, ask, icon_btn, run_bg, say
from .shield_pages import NAVY, chip, make_tbl, qr_pixmap, set_chip

HINT = "#475569"


class IPhonePage(Page):
    def __init__(self, repo, lc, win=None):
        super().__init__(repo, lc, "تطبيق الآيفون", "تطبيق المدير على الآيفون من Safari: دخول بالوجه أو البصمة وإشعارات فورية")
        self.win = win; self._head.hide(); self.v.setSpacing(12); self._exp = 0; self._busy = False
        self.v.addWidget(glassui.banner("تطبيق المدير على الآيفون", "يفتح من Safari من أي مكان، بدون App Store، بشهادة أمان موثوقة ودخول بالوجه أو البصمة", "phone"))

        # ---- شريط الحالة
        st = QHBoxLayout(); st.setSpacing(10)
        self.c_srv = chip("الخادم: …", "#4B5563", "#EEF0F3"); self.c_cert = chip("شهادة الأمان: …", "#4B5563", "#EEF0F3")
        self.c_dev = chip("الأجهزة: 0", "#4B5563", "#EEF0F3")
        for c in (self.c_srv, self.c_cert, self.c_dev):
            st.addWidget(c)
        st.addStretch()
        self.link = QLabel(); self.link.setTextInteractionFlags(Qt.TextSelectableByMouse); self.link.setStyleSheet("font-weight:800;color:%s;font-size:13.5px" % NAVY)
        st.addWidget(self.link); self.v.addLayout(st)

        body = QHBoxLayout(); body.setSpacing(12)
        left = QVBoxLayout(); left.setSpacing(12)

        # ---- ① الإعداد
        sf, sv = glassui.section("① الإعداد والاتصال من الخارج", None, "مرة واحدة فقط")
        g = QGridLayout(); g.setHorizontalSpacing(10); g.setVerticalSpacing(8)
        self.dom = QLineEdit(repo.setting("iphone_domain", "") or repo.setting("ext_ddns", "")); self.dom.setPlaceholderText(T("مثال: alnoor-hr"))
        self.tok = QLineEdit(); self.tok.setEchoMode(QLineEdit.Password)
        self.tok.setPlaceholderText(T("محفوظ") if repo.secret("ddns_token") else T("رمز DuckDNS (token)"))
        self.ext = QSpinBox(); self.ext.setRange(1, 65535); self.ext.setValue(int(float(iphone.setting(repo, "iphone_ext_port") or 443)))
        self.port = QSpinBox(); self.port.setRange(1024, 65535); self.port.setValue(int(float(iphone.setting(repo, "iphone_port") or 8790)))
        rows = (("الاسم الثابت (DuckDNS):", self.dom, ".duckdns.org"), ("رمز DuckDNS:", self.tok, ""),
                ("البورت الخارجي:", self.ext, "المقترح: 443"), ("بورت البرنامج:", self.port, "داخل الشبكة"))
        for i, (t, w, hint) in enumerate(rows):
            g.addWidget(QLabel(T(t)), i, 0); g.addWidget(w, i, 1)
            h = QLabel(T(hint)); h.setStyleSheet("color:%s;font-size:12px" % HINT); g.addWidget(h, i, 2)
        g.setColumnStretch(1, 1); sv.addLayout(g)
        self.bio = QCheckBox(T("الدخول بالوجه أو البصمة إلزامي بعد الربط")); self.bio.setChecked(iphone.setting(repo, "iphone_bio") == "1")
        self.push = QCheckBox(T("إشعارات فورية بالطلبات الجديدة والتنبيهات")); self.push.setChecked(iphone.setting(repo, "iphone_push") == "1")
        sv.addWidget(self.bio); sv.addWidget(self.push)
        bb = QHBoxLayout()
        self.b_go = icon_btn("حفظ وتشغيل", self.save_run, "check", "", "", perm="automation", primary=True); bb.addWidget(self.b_go)
        self.b_stop = icon_btn("إيقاف", self.stop, "ban", "", "", perm="automation"); bb.addWidget(self.b_stop)
        self.b_diag = icon_btn("فحص الاتصال", self.diagnose, "refresh", "", "", perm="automation"); bb.addWidget(self.b_diag)
        bb.addStretch(); sv.addLayout(bb)
        self.log = QPlainTextEdit(); self.log.setReadOnly(True); self.log.setMaximumHeight(190)
        self.log.setPlaceholderText(T("خطوات التشغيل تظهر هنا: تحديث الاسم الثابت، فتح البورت على الراوتر، وإصدار شهادة الأمان."))
        sv.addWidget(self.log)
        left.addWidget(sf)

        # ---- ③ الأجهزة
        df, dv = glassui.section("③ أجهزة الآيفون المربوطة", None)
        self.devs = make_tbl(["الجهاز", "الحساب", "الوجه أو البصمة", "الإشعارات", "آخر دخول", "العنوان"], [0, 1]); self.devs.setMinimumHeight(170); dv.addWidget(self.devs)
        db = QHBoxLayout(); db.addWidget(icon_btn("إلغاء الربط", self.unlink, "trash", "", "", perm="automation")); db.addStretch(); dv.addLayout(db)
        left.addWidget(df)
        lw = QWidget(); lw.setLayout(left); body.addWidget(lw, 6)

        # ---- ② إضافة آيفون
        right = QVBoxLayout(); right.setSpacing(12)
        af, av = glassui.section("② إضافة آيفون", None, "لكل مدير رمزه")
        uh = QHBoxLayout(); uh.addWidget(QLabel(T("الحساب:"))); self.user = QComboBox(); uh.addWidget(self.user, 1); av.addLayout(uh)
        av.addWidget(icon_btn("إنشاء رمز الربط", self.make, "key", "", "", perm="automation", primary=True))
        self.qr = QLabel(); self.qr.setFixedSize(230, 230); self.qr.setAlignment(Qt.AlignCenter)
        self.qr.setStyleSheet("background:#fff;border:2px solid #CBD5E1;border-radius:18px;color:#94A3B8;font-size:13px")
        self.qr.setText(T("الرمز يظهر هنا")); av.addWidget(self.qr, 0, Qt.AlignCenter)
        self.exp_l = QLabel(""); self.exp_l.setAlignment(Qt.AlignCenter); self.exp_l.setStyleSheet("font-weight:800;color:#B45309"); av.addWidget(self.exp_l)
        steps = QLabel(T("1. افتح الكاميرا على الآيفون وامسح الرمز، فيفتح Safari.\n2. اكتب كلمة مرور الحساب مرة واحدة.\n"
                         "3. فعّل الدخول بالوجه أو البصمة.\n4. من زر المشاركة اختر «إضافة إلى الشاشة الرئيسية».\n5. افتح التطبيق من أيقونته وفعّل الإشعارات من «المزيد»."))
        steps.setWordWrap(True); steps.setStyleSheet("font-size:13px;line-height:150%;color:#14223F"); av.addWidget(steps)
        right.addWidget(af)
        pf, pv = glassui.section("طبقات الحماية", None)
        for t in ("رابط HTTPS بشهادة موثوقة من Let's Encrypt", "رمز ربط لمرة واحدة صالح 15 دقيقة", "مفتاح الوجه أو البصمة لا يخرج من الآيفون",
                  "الجلسة تنتهي بعد 30 دقيقة دون استعمال", "نفس صلاحيات الحساب ونطاق أقسامه", "حظر تلقائي بعد محاولات خاطئة وإشعار عند كل ربط"):
            l = QLabel("•  " + T(t)); l.setWordWrap(True); l.setStyleSheet("font-size:12.5px;color:#14223F"); pv.addWidget(l)
        right.addWidget(pf); right.addStretch()
        rw = QWidget(); rw.setLayout(right); body.addWidget(rw, 4)
        self.v.addLayout(body, 1)

        self._fill_users(); self.refresh()
        self._t = QTimer(self); self._t.timeout.connect(self._tick); self._t.start(1000)

    # ------------------------------------------------------------------
    def _fill_users(self):
        from .. import mobile
        self.user.clear()
        for r in self.repo.db.q("SELECT * FROM users WHERE active=1 ORDER BY username"):
            r = dict(r)
            try:
                if not mobile.account_mgr_perms(r):
                    continue
            except Exception:
                pass
            self.user.addItem("%s  (%s)" % (r.get("full_name") or r["username"], r["username"]), r["username"])

    def _srv(self):
        return getattr(self.win, "iphone", None) if self.win else None

    def refresh(self):
        on = iphone.setting(self.repo, "iphone_enabled") == "1"
        s = self._srv()
        set_chip(self.c_srv, T("الخادم: يعمل") if s else (T("الخادم: متوقف") if not on else T("الخادم: لم يبدأ")), "ok" if s else ("gray" if not on else "bad"))
        ci = iphone.cert_info(self.repo)
        if ci["trusted"]:
            set_chip(self.c_cert, T("شهادة الأمان: موثوقة حتى %s") % ci["expires"], "ok" if (ci["days"] or 0) >= 15 else "warn")
        else:
            set_chip(self.c_cert, T("شهادة الأمان: لم تصدر بعد"), "warn" if on else "gray")
        lst = iphone.device_list(self.repo)
        set_chip(self.c_dev, T("الأجهزة: %d") % len(lst), "info" if lst else "gray")
        self.link.setText(iphone.link(self.repo) if iphone.domain(self.repo) else "")
        self.devs.setRowCount(0)
        for d in lst:
            i = self.devs.rowCount(); self.devs.insertRow(i)
            for j, v in enumerate((d["name"], d["user"], T("مفعّل") if d["bio"] else T("غير مفعّل"), T("مفعّلة") if d["push"] else T("متوقفة"),
                                   d["last"] or d["created"], d["ip"])):
                it = QTableWidgetItem(v); it.setData(Qt.UserRole, d["id"]); self.devs.setItem(i, j, it)

    def _tick(self):
        if not self.isVisible():
            return
        if self._exp:
            left = int(self._exp - datetime.now().timestamp())
            if left <= 0:
                self._exp = 0; self.qr.clear(); self.qr.setText(T("انتهت صلاحية الرمز")); self.exp_l.setText("")
            else:
                self.exp_l.setText(T("صالح لمدة %d:%02d") % (left // 60, left % 60))

    def _say(self, line):
        self.log.appendPlainText(line)

    # ------------------------------------------------------------------
    def save_run(self):
        if self._busy:
            return
        name = self.dom.text().strip().lower().replace("https://", "").replace(".duckdns.org", "").strip("/")
        if not name:
            say(self, T("اكتب الاسم الثابت من DuckDNS أولاً (مثل: alnoor-hr)."), True); return
        tok = self.tok.text().strip()
        if not tok and not self.repo.secret("ddns_token"):
            say(self, T("اكتب رمز DuckDNS أولاً. تجده في موقع duckdns.org بعد تسجيل الدخول."), True); return
        r = self.repo
        r.set_setting("iphone_domain", name); r.set_setting("iphone_ext_port", str(self.ext.value())); r.set_setting("iphone_port", str(self.port.value()))
        r.set_setting("iphone_bio", "1" if self.bio.isChecked() else "0"); r.set_setting("iphone_push", "1" if self.push.isChecked() else "0")
        if tok:
            r.set_secret("ddns_token", tok); self.tok.clear(); self.tok.setPlaceholderText(T("محفوظ"))
        r.set_setting("iphone_enabled", "1")
        r.audit(getattr(self, "username", "") or "admin", "تشغيل تطبيق الآيفون على %s" % iphone.domain(r))
        self.log.clear(); self._busy = True; self.b_go.setEnabled(False)
        msgs = []

        def job():
            from .. import extaccess
            out = []
            try:
                ok = extaccess.duckdns_update(name, r.secret("ddns_token") or "")
                out.append(T("تحديث الاسم الثابت") if ok else T("تعذّر تحديث الاسم الثابت: تأكد من الاسم والرمز"))
            except Exception as e:
                out.append(T("الاسم الثابت: %s") % str(e)[:120])
            try:
                ok, m = iphone.router_open(r)
                out.append(T(m))
            except Exception as e:
                out.append(T("فتح البورت: %s") % str(e)[:120])
            try:
                ok, m = iphone.win_open(r)
                if ok is not None:
                    out.append(T(m))
            except Exception as e:
                out.append(T("جدار حماية ويندوز: %s") % str(e)[:120])
            ci = iphone.cert_info(r)
            if ci["trusted"] and (ci["days"] or 0) >= 30:
                out.append(T("شهادة الأمان موثوقة حتى %s") % ci["expires"])
            else:
                try:
                    exp = iphone.obtain_cert(r, log=lambda s: None)
                    out.append(T("صدرت شهادة الأمان، صالحة حتى %s") % exp.strftime("%Y-%m-%d") if exp else T("صدرت شهادة الأمان"))
                except Exception as e:
                    out.append(T("شهادة الأمان: %s") % str(e)[:160])
            return out

        def done(res, err):
            self._busy = False; self.b_go.setEnabled(True)
            for line in (res or []):
                self._say(line)
            if err:
                self._say(T("خطأ: %s") % str(err)[:160])
            e = self.win.apply_iphone() if self.win else ""
            self._say(e if e else T("الخادم يعمل على %s") % iphone.link(r))
            self.refresh()
        run_bg(self, job, done)

    def diagnose(self):
        """101.0.1: يفحص كل خطوة بين الآيفون والسيرفر ويكتب أين المشكلة."""
        if self._busy:
            return
        self._busy = True; self.b_diag.setEnabled(False); self.log.clear(); self._say(T("جارٍ فحص الاتصال…"))
        r, running = self.repo, bool(self._srv())
        word = {"ok": "سليم", "warn": "انتبه", "bad": "مشكلة", "info": "معلومة"}

        def done(rows, err):
            self._busy = False; self.b_diag.setEnabled(True); self.log.clear()
            if err:
                self._say(T("تعذّر الفحص: %s") % str(err)[:160]); return
            for st, title, detail in rows or []:
                self._say("[%s] %s%s" % (T(word.get(st, st)), T(title), (": " + T(detail)) if detail else ""))
            bad = [x for x in rows or [] if x[0] == "bad"]
            self._say("")
            self._say(T("النتيجة: لا توجد مشكلة من جهة السيرفر. جرّب الرابط من آيفون على بيانات الجوال.") if not bad
                      else T("النتيجة: %d مشكلة، أصلحها بالترتيب من الأعلى.") % len(bad))
            self.log.verticalScrollBar().setValue(0)                  # النتيجة تُقرأ من أول خطوة
        run_bg(self, lambda: iphone.diagnose(r, running), done)

    def stop(self):
        if not ask(self, "إيقاف تطبيق الآيفون؟ الأجهزة المربوطة لن تتمكن من الدخول حتى تشغّله من جديد."):
            return
        self.repo.set_setting("iphone_enabled", "0")
        if self.win:
            self.win.apply_iphone()
        self.refresh()

    def make(self):
        u = self.user.currentData()
        if not u:
            say(self, T("لا يوجد حساب يملك صلاحيات تطبيق المدير."), True); return
        if not iphone.domain(self.repo) or iphone.setting(self.repo, "iphone_enabled") != "1":
            say(self, T("شغّل تطبيق الآيفون أولاً من «حفظ وتشغيل»."), True); return
        try:
            _, url = iphone.new_enroll(self.repo, u, getattr(self, "username", "") or "admin")
        except ValueError as e:
            say(self, T(str(e)), True); return
        pm = qr_pixmap(url, 220)
        if pm:
            self.qr.setPixmap(pm)
        else:
            self.qr.setText(url)
        self._exp = datetime.now().timestamp() + iphone.ENROLL_TTL; self._tick()

    def unlink(self):
        row = self.devs.currentRow()
        if row < 0:
            say(self, T("اختر الجهاز من الجدول أولاً."), True); return
        did = self.devs.item(row, 0).data(Qt.UserRole); name = self.devs.item(row, 0).text()
        if not ask(self, T("إلغاء ربط «%s»؟ سيحتاج رمز ربط جديد للدخول.") % name):
            return
        iphone.revoke(self.repo, did, getattr(self, "username", "") or "admin")
        s = self._srv()
        if s:
            s.state.end_device(did)
        self.refresh()
