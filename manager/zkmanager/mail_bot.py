"""استقبال طلبات تفعيل تلقائياً عبر البريد (IMAP) — نفس فكرة بوت تيليجرام بالضبط: العميل يرسل طلبه
(رسالة بصيغة ثابتة فيها رقم جهازه، تُنشأ تلقائياً من زر «طلب الكود بالبريد» داخل برنامج العميل)، هذا
الملف يفحص صندوق بريد المالك كل فترة، يتعرّف على رسائل الطلب فقط (بمطابقة صيغتها)، يعرضها كقائمة معلّقة
بالواجهة، وبضغطة «موافقة» يصدر الكود تلقائياً ويرسله للعميل بالبريد (SMTP).

أمان مهم: لا تُفحص إلا الرسائل غير المقروءة، ولا تُعلَّم «مقروءة» إلا الرسالة التي عُرفت فعلاً كطلب تفعيل
صالح (عبر lf.parse_request) — أي بريد آخر (شخصي أو عادي) في نفس الصندوق لا يُلمس ولا يتغيّر إطلاقاً."""
import email, imaplib, threading, time
from email.header import decode_header
from email.utils import parseaddr
from datetime import date

from zkapp import licformat as lf
from . import mailer
from .telegram_bot import add_months

POLL_SECS = 20
MAX_PENDING = 200


class ImapError(Exception):
    pass


def real_connect_factory(cfg):
    """يرجع دالة بلا وسائط تفتح اتصال IMAP مسجَّل دخول جاهز. تُستبدل بمحاكاة في الاختبارات."""
    def connect():
        try:
            m = imaplib.IMAP4_SSL(cfg["host"], int(cfg.get("port") or 993), timeout=20)
            m.login(cfg["user"], cfg["password"])
            return m
        except Exception as e:
            raise ImapError(str(e)[:160])
    return connect


def _decode(raw):
    if not raw:
        return ""
    out = []
    for txt, enc in decode_header(raw):
        out.append(txt.decode(enc or "utf-8", "ignore") if isinstance(txt, bytes) else txt)
    return "".join(out)


def _text_body(msg):
    if msg.is_multipart():
        for part in msg.walk():
            if part.get_content_type() == "text/plain" and not part.get_filename():
                try:
                    return part.get_payload(decode=True).decode(part.get_content_charset() or "utf-8", "ignore")
                except Exception:
                    continue
        return ""
    try:
        return msg.get_payload(decode=True).decode(msg.get_content_charset() or "utf-8", "ignore")
    except Exception:
        return str(msg.get_payload() or "")


class MailBot:
    def __init__(self, vault, connect_factory=real_connect_factory):
        self.V, self.connect_factory = vault, connect_factory
        self.on = False
        self.pending = {}      # mid -> {mid, customer, phone, email, ts}
        self.err = ""
        self.th = None

    # -------------------------------------------------------------- إعدادات
    def cfg(self):
        """إعدادات IMAP + نفس مستخدم وكلمة سر SMTP (صندوق بريد واحد للاستقبال والإرسال)."""
        c = dict(self.V.imap())
        sm = self.V.settings().get("smtp", {})
        c["user"], c["password"] = sm.get("user", ""), sm.get("password", "")
        return c

    def ready(self):
        c = self.cfg()
        return bool(c.get("host") and c.get("user") and c.get("password"))

    def verify(self, cfg=None):
        """يتحقق من صحة إعدادات IMAP باتصال فعلي (يقبل إعدادات غير محفوظة بعد من الواجهة). يرمي ImapError
        برسالة مفهومة عند الفشل."""
        c = cfg or self.cfg()
        m = self.connect_factory(c)()
        try:
            typ, _ = m.select(c.get("folder") or "INBOX", readonly=True)
            if typ != "OK":
                raise ImapError("تعذّر فتح المجلد %s" % (c.get("folder") or "INBOX"))
        finally:
            try:
                m.logout()
            except Exception:
                pass
        return True

    # -------------------------------------------------------------- التشغيل
    def start(self):
        if not (self.V.imap().get("enabled") and self.ready()):
            return False
        self.stop()
        self.on = True
        self.th = threading.Thread(target=self._loop, daemon=True)
        self.th.start()
        return True

    def stop(self):
        self.on = False

    def _loop(self):
        while self.on:
            try:
                self._poll_once()
                self.err = ""
            except ImapError as e:
                self.err = str(e)
            except Exception as e:
                self.err = str(e)[:120]
            for _ in range(POLL_SECS):
                if not self.on:
                    return
                time.sleep(1)

    def _poll_once(self):
        if not self.ready():
            return
        c = self.cfg()
        m = self.connect_factory(c)()
        try:
            typ, _ = m.select(c.get("folder") or "INBOX")
            if typ != "OK":
                raise ImapError("تعذّر فتح المجلد")
            typ, data = m.search(None, "UNSEEN")
            if typ != "OK":
                return
            for num in (data[0].split() if data and data[0] else []):
                self._handle_one(m, num)
        finally:
            try:
                m.logout()
            except Exception:
                pass

    def _handle_one(self, m, num):
        typ, data = m.fetch(num, "(RFC822)")
        if typ != "OK" or not data or not data[0]:
            return
        msg = email.message_from_bytes(data[0][1])
        body = _text_body(msg)
        try:
            d = lf.parse_request(body)
        except lf.LicError:
            return                              # ليست رسالة طلب تفعيل — تُترك كما هي تماماً (غير مقروءة)
        m.store(num, "+FLAGS", "\\Seen")          # طلب حقيقي: عُلّمت مقروءة فلا تُعاد معالجتها كل مرة
        sender = parseaddr(msg.get("From") or "")[1] or d.get("email", "")
        if len(self.pending) >= MAX_PENDING and d["mid"] not in self.pending:
            return
        self.pending[d["mid"]] = {"mid": d["mid"], "customer": d.get("customer") or "-", "phone": d.get("phone", ""),
                                   "email": sender, "ts": time.strftime("%Y-%m-%d %H:%M")}

    # -------------------------------------------------------------- عمليات (تُستدعى أيضاً من الواجهة)
    def approve(self, mid, months=None, preset=None):
        p = self.pending.get(mid)
        if not p:
            return None
        tgc = self.V.tg()
        n = int(tgc.get("months", 12)) if months is None else int(months)
        exp = add_months(date.today(), n) if n else None
        feats = lf.PRESETS.get(preset or tgc.get("preset", "full"), lf.PRESETS["full"])[1]
        cust = self.V.issue(None, p["customer"], p["mid"], exp, list(feats), 65535, 255,
                             phone=p.get("phone", ""), notes="طلب بريد تلقائي", email=p.get("email", ""))
        self.pending.pop(mid, None)
        if p.get("email"):
            try:
                mailer.send(self.V.settings().get("smtp", {}), p["email"],
                            "أكواد تفعيل AUREX HR PRO - " + cust["customer"],
                            lf.codes_email_body(cust["customer"], cust["mid"], cust["exp"], cust["activation"], lf.key_id(self.V.public_text())))
            except mailer.MailError as e:
                self.err = "تعذّر إرسال الأكواد بالبريد: %s" % e
        return cust

    def reject(self, mid):
        return self.pending.pop(mid, None)
