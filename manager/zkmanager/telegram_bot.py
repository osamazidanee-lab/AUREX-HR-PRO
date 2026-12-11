"""بوت تيليجرام للرد التلقائي بأكواد التفعيل.

التدفق: العميل يضغط زر «تيليجرام» في برنامجه -> يفتح البوت بـ /start <رقم الجهاز> -> يكتب اسم منشأته
-> يصلك إشعار بزر «موافقة / رفض» (أو يُصدر تلقائياً إن فعّلت الوضع التلقائي) -> يصل العميل كوداه.
الرقم الذي تُرسله للعميل لا يعمل إلا على جهازه، ولا يصدر شيء إلا من هذا الجهاز (المفتاح الخاص لا يغادره).
"""
import hmac, json, secrets, threading, time, urllib.request
from calendar import monthrange
from datetime import date
from zkapp import licformat as lf
from . import store

RATE_N, RATE_WIN = 5, 600
MAX_PENDING = 200


def add_months(d, n):
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, monthrange(y, m)[1]))


class TgError(Exception):
    pass


def real_api(token):
    def call(method, **params):
        req = urllib.request.Request("https://api.telegram.org/bot%s/%s" % (token, method),
                                     json.dumps(params).encode("utf-8"), {"Content-Type": "application/json"})
        try:
            r = json.loads(urllib.request.urlopen(req, timeout=int(params.get("timeout", 0)) + 15).read().decode("utf-8"))
        except Exception as e:
            raise TgError(str(e)[:120])
        if not r.get("ok"):
            raise TgError(r.get("description", "خطأ من تيليجرام"))
        return r["result"]
    return call


class Bot:
    def __init__(self, vault, api_factory=real_api):
        self.V, self.api_factory = vault, api_factory
        self.api = None
        self.on = False
        self.offset = 0
        self.pending = {}      # mid -> {mid, chat, name, user, ts}
        self.sql_pending = {}  # 6.1.0: طلبات كود إدارة SQL Server
        self.state = {}        # chat -> {"mid", "t"}   ينتظر اسم المنشأة
        self.rate = {}
        self.err = ""
        self.th = None
        self.mu = threading.RLock()

    # ------------------------------------------------------------ إعدادات
    def cfg(self):
        return self.V.tg()

    def start(self):
        c = self.cfg()
        if not (c.get("enabled") and c.get("token")):
            return False
        self.stop()
        self.api = self.api_factory(c["token"])
        self.on = True
        self.th = threading.Thread(target=self._loop, daemon=True)
        self.th.start()
        return True

    def stop(self):
        self.on = False

    def verify(self, token):
        """يتحقق من التوكن ويعيد اسم البوت (username)."""
        me = self.api_factory(token)("getMe")
        return me.get("username", "")

    def expiry_alerts(self, today=None):
        """تنبيه المالك على تيليجرام قبل انتهاء اشتراك العميل بـ 30 و7 أيام وعند الانتهاء (مرة لكل مرحلة، ويُعاد بعد التجديد)."""
        c = self.cfg(); owner = c.get("owner")
        if not (owner and self.api):
            return 0
        today = today or date.today(); n = 0
        for cu in list(self.V.customers()):
            if cu.get("archived") or not cu.get("exp"):
                continue
            d = (date.fromisoformat(cu["exp"]) - today).days
            lvl = 0 if d <= 0 else 7 if d <= 7 else 30 if d <= 30 else None
            if lvl is None:
                continue
            mark = "%s:%d" % (cu["exp"], lvl)
            if cu.get("alert") == mark:
                continue
            txt = ("⛔ انتهى اشتراك «%s» (%s)" % (cu["customer"], cu["exp"])) if d <= 0 else \
                  "⏰ اشتراك «%s» ينتهي بعد %d يوم (%s)\nللتجديد: افتح برنامج التفعيل ← العملاء ← تجديد." % (cu["customer"], d, cu["exp"])
            self.say(owner, txt)
            cu["alert"] = mark; n += 1
        if n:
            self.V._save_reg()
        return n

    def _loop(self):
        api = self.api; last_chk = 0
        while self.on and api is self.api:
            try:
                if time.time() - last_chk > 3600:
                    last_chk = time.time()
                    try:
                        self.expiry_alerts()
                    except store.Locked:
                        pass
                ups = api("getUpdates", offset=self.offset, timeout=25)
                self.err = ""
                for u in ups:
                    self.offset = u["update_id"] + 1
                    try:
                        self.handle(u)
                    except store.Locked:
                        pass
                    except Exception as e:      # لا يجوز لخطأ في رسالة واحدة أن يوقف البوت
                        self.err = "خطأ: %s" % str(e)[:100]
            except TgError as e:
                self.err = str(e)
                time.sleep(5)
            except Exception as e:
                self.err = str(e)[:100]
                time.sleep(5)

    # ------------------------------------------------------------ إرسال
    def say(self, chat, text, kb=None):
        p = {"chat_id": chat, "text": text}
        if kb:
            p["reply_markup"] = {"inline_keyboard": kb}
        try:
            self.api("sendMessage", **p)
        except TgError as e:
            self.err = str(e)

    def _limited(self, chat):
        now = time.time()
        L = [t for t in self.rate.get(chat, []) if now - t < RATE_WIN]
        if len(L) >= RATE_N:
            self.rate[chat] = L
            return True
        L.append(now)
        self.rate[chat] = L
        return False

    # ------------------------------------------------------------ معالجة
    def handle(self, u):
        if "callback_query" in u:
            return self._callback(u["callback_query"])
        m = u.get("message") or {}
        chat = (m.get("chat") or {}).get("id")
        text = (m.get("text") or "").strip()
        if not chat or not text or (m.get("chat") or {}).get("type") != "private":
            return
        who = m.get("from") or {}
        name = ((who.get("first_name", "") + " " + who.get("last_name", "")).strip() or who.get("username", ""))[:60]
        user = who.get("username", "")
        if text.startswith("/owner"):
            return self._bind(chat, text[6:].strip())
        if text.startswith("/start"):
            arg = text[6:].strip()
            if not arg:
                return self.say(chat, "أهلاً بك في خدمة تفعيل AUREX HR PRO.\nاضغط زر «تيليجرام» داخل برنامجك ليُرسل رقم جهازك تلقائياً.")
            if arg.lower().startswith("sql"):
                return self._sql_request(chat, arg[3:], name, user)
            return self._request(chat, arg, name, user)
        st = self.state.get(chat)
        if st and time.time() - st["t"] < 900 and not text.startswith("/"):
            del self.state[chat]
            return self._submit(chat, st["mid"], text[:60], user or name)
        self.say(chat, "اضغط زر «تيليجرام» داخل برنامجك لإرسال طلب التفعيل.")

    def _bind(self, chat, code):
        c = self.cfg()
        if not c.get("bind") or not hmac.compare_digest(code, c["bind"]) or self._limited(("o", chat)):
            return self.say(chat, "رمز الربط غير صحيح.")
        self.V.save_tg(owner=chat, bind="")
        self.say(chat, "✅ تم ربط هذه المحادثة كمحادثة المالك. ستصلك هنا طلبات التفعيل لتوافق عليها بضغطة واحدة.")

    def _request(self, chat, arg, name, user):
        if self._limited(chat):
            return self.say(chat, "طلبات كثيرة. حاول بعد قليل.")
        try:
            mid = lf.fmt_mid(lf.mid_bytes(arg))
        except lf.LicError:
            return self.say(chat, "رقم الجهاز غير صحيح. افتح الرابط من داخل البرنامج.")
        self.state[chat] = {"mid": mid, "t": time.time()}
        self.say(chat, "رقم جهازك: %s\nاكتب الآن اسم المنشأة / الشركة لإكمال الطلب." % mid)

    def _sql_request(self, chat, arg, name, user):
        """6.1.0: طلب «كود إدارة SQL Server» من صفحة SQL Server بالبرنامج — يصلك للموافقة، ولا يصدر إلا بموافقتك."""
        if self._limited(chat):
            return self.say(chat, "طلبات كثيرة. حاول بعد قليل.")
        try:
            mid = lf.fmt_mid(lf.mid_bytes(arg))
        except lf.LicError:
            return self.say(chat, "رقم الجهاز غير صحيح. افتح الرابط من صفحة SQL Server داخل البرنامج.")
        if len(self.sql_pending) >= MAX_PENDING and mid not in self.sql_pending:
            return self.say(chat, "الخدمة مشغولة. حاول لاحقاً.")
        self.sql_pending[mid] = {"mid": mid, "chat": chat, "name": name, "user": user, "ts": time.strftime("%Y-%m-%d %H:%M")}
        self.say(chat, "🔐 استلمنا طلب كود إدارة SQL Server لجهازك %s.\nيصلك الكود هنا بعد موافقة المالك (صالح 48 ساعة)." % mid)
        c = self.cfg(); cust = self._registered(mid)
        if c.get("owner"):
            self.say(c["owner"], "🔐 طلب كود إدارة SQL Server\nالعميل: %s\nتيليجرام: %s\nالجهاز: %s" % (
                cust["customer"] if cust else "⚠️ غير مسجّل عندك", "@" + user if user else (name or "-"), mid),
                [[{"text": "✅ إرسال الكود", "callback_data": "sok:" + mid.replace("-", "")}, {"text": "❌ رفض", "callback_data": "sno:" + mid.replace("-", "")}]])

    def approve_sql(self, mid):
        p = self.sql_pending.pop(mid, None)
        if not p:
            return None
        code = self.V.sqlcode_for(mid)
        self.say(p["chat"], code)
        self.say(p["chat"], "انسخ الرسالة السابقة كاملة، وفي صفحة «SQL Server» بالبرنامج الصقها واضغط «فتح الإدارة بكود المالك».")
        return code

    def reject_sql(self, mid):
        p = self.sql_pending.pop(mid, None)
        if p:
            self.say(p["chat"], "لم تتم الموافقة على طلب كود إدارة SQL Server.")
        return p

    def _registered(self, mid):
        for c in self.V.customers():
            if c["mid"] == mid and not c.get("archived") and self.V.status(c) in ("active", "soon"):
                return c
        return None

    def _submit(self, chat, mid, cname, user):
        if len(self.pending) >= MAX_PENDING and mid not in self.pending:
            return self.say(chat, "الخدمة مشغولة. حاول لاحقاً.")
        self.pending[mid] = {"mid": mid, "chat": chat, "name": cname, "user": user, "ts": time.strftime("%Y-%m-%d %H:%M")}
        c = self.cfg()
        self.say(chat, "✅ استلمنا طلبك وسنرد عليك بالأكواد هنا بمجرد الموافقة.")
        if c.get("owner"):
            self.say(c["owner"], "🔔 طلب تفعيل جديد\nالمنشأة: %s\nتيليجرام: %s\nالجهاز: %s" % (cname, "@" + user if user else "-", mid),
                     [[{"text": "✅ موافقة (%s)" % self._dur(c), "callback_data": "ok:" + mid.replace("-", "")},
                       {"text": "❌ رفض", "callback_data": "no:" + mid.replace("-", "")}]])

    @staticmethod
    def _dur(c):
        n = int(c.get("months", 12))
        return "دائم" if n == 0 else "%d شهر" % n

    def _callback(self, q):
        c = self.cfg()
        chat = ((q.get("message") or {}).get("chat") or {}).get("id")
        if not c.get("owner") or chat != c["owner"]:
            return
        act, _, raw = (q.get("data") or "").partition(":")
        try:
            mid = lf.fmt_mid(lf.mid_bytes(raw))
        except lf.LicError:
            return
        try:
            self.api("answerCallbackQuery", callback_query_id=q.get("id"))
        except TgError:
            pass
        if act in ("sok", "sno"):
            if mid not in self.sql_pending:
                return self.say(chat, "هذا الطلب لم يعد معلقاً.")
            if act == "sok":
                return self.say(chat, "✅ أُرسل كود إدارة SQL Server." if self.approve_sql(mid) else "تعذر الإصدار.")
            self.reject_sql(mid); return self.say(chat, "تم الرفض.")
        if mid not in self.pending:
            return self.say(chat, "هذا الطلب لم يعد معلقاً.")
        if act == "ok":
            r = self.approve(mid)
            self.say(chat, "✅ تم الإصدار وإرسال الأكواد." if r else "تعذر الإصدار.")
        elif act == "no":
            p = self.reject(mid)
            self.say(chat, "تم الرفض.")

    # ------------------------------------------------------------ عمليات (تُستدعى أيضاً من الواجهة)
    def approve(self, mid, months=None):
        p = self.pending.get(mid)
        if not p:
            return None
        c = self.cfg()
        n = int(c.get("months", 12)) if months is None else int(months)
        exp = add_months(date.today(), n) if n else None
        feats = lf.PRESETS.get(c.get("preset", "full"), lf.PRESETS["full"])[1]
        cust = self.V.issue(None, p["name"], mid, exp, list(feats), 65535, 255, notes="طلب تيليجرام @%s" % p["user"])
        self.pending.pop(mid, None)
        self._send_codes(p["chat"], cust)
        return cust

    def reject(self, mid):
        p = self.pending.pop(mid, None)
        if p:
            self.say(p["chat"], "نعتذر، لم تتم الموافقة على الطلب. تواصل مع المالك مباشرة.")
        return p

    def _send_codes(self, chat, c):
        self.say(chat, lf.codes_email_body(c["customer"], c["mid"], c["exp"], c["activation"], lf.key_id(self.V.public_text())))
        self.say(chat, "انسخ الرسالة السابقة كاملة، وفي البرنامج اضغط «لصق من الحافظة» ثم «تفعيل».")
