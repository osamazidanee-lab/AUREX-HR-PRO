"""إرسال بريد مباشر من مدير التراخيص (SMTP). كلمة سر البريد تُحفظ مشفّرة داخل سجل المدير فقط."""
import smtplib, ssl
from email.header import Header
from email.message import EmailMessage
from email.utils import formataddr


class MailError(Exception):
    pass


def send(cfg, to, subject, body):
    host, user, pw = (cfg.get("host") or "").strip(), (cfg.get("user") or "").strip(), cfg.get("password") or ""
    if not (host and user and pw):
        raise MailError("إعدادات البريد غير مكتملة (الخادم / المستخدم / كلمة السر)")
    if not to or "@" not in to:
        raise MailError("بريد المستلم غير صحيح")
    port = int(cfg.get("port") or 465)
    mode = cfg.get("security") or "ssl"
    msg = EmailMessage()
    msg["Subject"] = str(Header(subject, "utf-8"))
    msg["From"] = formataddr((str(Header(cfg.get("from_name") or "Osama Zidan - IT & Communication Technology", "utf-8")), user))
    msg["To"] = to
    msg.set_content(body, charset="utf-8")
    try:
        if mode == "ssl":
            s = smtplib.SMTP_SSL(host, port, timeout=20, context=ssl.create_default_context())
        else:
            s = smtplib.SMTP(host, port, timeout=20)
            if mode == "starttls":
                s.starttls(context=ssl.create_default_context())
        try:
            s.login(user, pw)
            s.send_message(msg)
        finally:
            try:
                s.quit()
            except Exception:
                pass
    except smtplib.SMTPAuthenticationError:
        raise MailError("فشل تسجيل الدخول للبريد: تحقق من المستخدم وكلمة السر (في Gmail استعمل «كلمة مرور التطبيق»)")
    except (smtplib.SMTPException, OSError) as e:
        raise MailError("تعذّر الإرسال: %s" % e)
