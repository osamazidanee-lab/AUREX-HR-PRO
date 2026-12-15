"""الترخيص في نسخة سطح المكتب: كود تفعيل واحد يُستعمل مرة واحدة.
الترخيص يُحفظ في ملف license.dat داخل مجلد بيانات البرنامج ويحذفه المزيل؛ والرقم التسلسلي المستهلك يبقى مسجلاً خارجه (consumed)
فلا يمكن إعادة استعمال الكود نفسه بعد حذف البرنامج وتنزيله من جديد.

REACTIVATION_EPOCH: رقم إصدار "موجة إعادة التفعيل". أي زيادة فيه (مثل التحديث الحالي) تجبر كل الأجهزة — حتى
المرخّصة فعلياً من قبل — على إعادة إدخال كود تفعيل جديد مرة واحدة فقط عند أول تشغيل لهذا الإصدار، ثم ما يعاود
يطلب منهم شيء لحد ما يترفع الرقم مرة ثانية بالمستقبل."""
import os, time
from zkapp import license as lic, licformat as lf
from . import consumed

REACTIVATION_EPOCH = 1  # رفعه بأي تحديث مستقبلي = إجبار كل الأجهزة على إعادة تفعيل جديدة مرة واحدة


class Licensing:
    def __init__(self, db, path=None):
        self.db = db
        self.path = path or os.path.join(os.environ.get("ZK_DESK_DIR") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4"), "license.dat")
        self.info = None

    def _get(self, k, d=""):
        r = self.db.one("SELECT v FROM meta WHERE k=?", (k,))
        return r["v"] if r else d

    def _put(self, k, v):
        if self.db.one("SELECT k FROM meta WHERE k=?", (k,)):
            self.db.x("UPDATE meta SET v=? WHERE k=?", (str(v), k))
        else:
            self.db.insert("meta", {"k": k, "v": str(v)})

    def _mkey(self, base):
        """100.15.2: مفتاح خاص بهذا الجهاز داخل جدول meta المشترك (بالشبكة عدة أجهزة تشترك بنفس القاعدة)."""
        try:
            mid = lic.machine_id()
        except Exception:
            mid = ""
        return "%s@%s" % (base, mid) if mid else base

    def _last_seen(self, now):
        k = self._mkey("last_seen")
        v = self._get(k, "")
        if v == "" and k != "last_seen":
            # ترحيل: المفتاح العام القديم يُقرأ مرة لتهيئة مفتاح الجهاز فقط — ويُتجاهل إن كان بالمستقبل
            # (ساعة جهاز آخر مضبوطة خطأ كانت تقفل كل الأجهزة)؛ ملف seen المحلي يبقى يكشف إرجاع ساعة هذا الجهاز.
            g = int(self._get("last_seen", "0") or 0)
            v = g if g and g <= now + 86400 else 0
        return int(v or 0)

    def _read(self):
        try:
            return open(self.path, encoding="ascii").read().strip()
        except OSError:
            return ""

    def status(self):
        """(ok, رسالة)"""
        key = self._read()
        if not key:
            self.info = None
            return False, "البرنامج غير مفعّل"
        done_epoch = int(self._get("react_epoch", "0") or 0)
        if done_epoch < REACTIVATION_EPOCH:
            self.info = None
            return False, "صدر تحديث مهم على نظام التفعيل — رجاءً أدخل كود تفعيل جديد (مرة واحدة فقط) لمتابعة استعمال البرنامج."
        ok, msg, info = lic.parse(key)
        self.info = info if ok else None
        if not ok and ("يطابق مفتاح" in msg or "مفتاح مدير تراخيص مختلف" in msg):
            try:                                   # ترخيص قديم موقّع بمفتاح قديم: يُزال كلياً ويُطلب كود جديد
                os.remove(self.path)
            except OSError:
                pass
            return False, "أُزيل ترخيص قديم لا يطابق هذه النسخة. فعّل البرنامج بكود جديد من المالك."
        if ok and self.info and self._get(self._mkey("lic_revoked"), "") == self.info.get("serial"):
            # 100.13.0: المالك ألغى هذا الترخيص عن بعد (قائمة موقّعة من مدير التراخيص)
            self.info = None
            try:
                os.remove(self.path)
            except OSError:
                pass
            return False, "أُلغي هذا الترخيص من المالك. اطلب كود تفعيل جديداً عبر تيليجرام أو البريد."
        if ok:
            now = int(time.time())
            last = max(self._last_seen(now), lic._file_seen())
            if last and now < last - 86400:
                self.info = None
                return False, "تم اكتشاف تغيير في تاريخ الجهاز - صحّح التاريخ"
            if now - last > 60:
                self._put(self._mkey("last_seen"), now)
                lic._touch_seen(now)
        return ok, msg

    def activate(self, text):
        ok, msg, info = lic.parse(text)
        if not ok:
            return False, msg
        mid = lic.machine_id()
        if consumed.is_used(mid, info["serial"]):
            return False, "هذا الكود استُعمل من قبل على هذا الجهاز ولا يمكن استعماله مرة ثانية. اطلب كوداً جديداً من المالك."
        code = lf.clean_code(lf.extract_code(text, lf.TAG_ACT))
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        open(self.path, "w", encoding="ascii").write(code)
        consumed.mark(mid, info["serial"])
        now = int(time.time())
        self._put(self._mkey("last_seen"), now)
        self._put("react_epoch", REACTIVATION_EPOCH)
        lic._touch_seen(now)
        return self.status()

    def check_revoked(self, doc=None):
        """يجلب قائمة التراخيص الملغاة الموقّعة من المالك؛ إن كان ترخيص هذا الجهاز فيها يُسجَّل الإلغاء (يتوقف عند الفحص التالي)."""
        from . import protect
        serial = (self.info or {}).get("serial")
        if not serial:
            return False
        k = self._mkey("lic_revoked")
        if protect.check_revoked(self.db, serial, lic._pub(), doc):
            if self._get(k, "") != serial:
                protect.record_incident("أُلغي ترخيص هذا الجهاز من المالك (رقم %s)" % serial)
            self._put(k, serial)
            return True
        if self._get(k, ""):                       # 100.15.2: المالك أعاد الترخيص (قائمة أحدث) — يُزال الإلغاء
            self._put(k, "")
        return False

    def plan_text(self):
        """100.35.6: اسم خطة التفعيل (تجريبي/سنوي/دائم/مخصص) والأيام المتبقية — للعرض فقط."""
        from datetime import date
        i = self.info or {}
        if not i:
            return "", None
        plan = i.get("plan") or ("perm" if not i.get("exp") else "")
        left = (i["exp"] - date.today()).days if i.get("exp") else None
        return lf.plan_name(plan), left

    def has(self, feature):
        return bool(self.info and feature in self.info["features"])

    def limits(self):
        i = self.info or {}
        return i.get("max_emp", 0), i.get("max_dev", 0)
