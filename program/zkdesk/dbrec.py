"""100.17.0: استرجاع كلمة سر قاعدة البيانات (الجهاز الرئيسي/السيرفر وكل جهاز) عبر مالك البرنامج.

عند كل فتح ناجح للقاعدة تُحفظ بجانب ملف كلمة السر نسخة من مفتاح البيانات مشفّرة لمفتاح المالك فقط
(ملف «.rec»). إن نُسيت كلمة السر: البرنامج يرسل طلباً قصيراً عبر تيليجرام أو البريد ← «مدير التراخيص» يرد بكود
[ZK-REC] صالح 48 ساعة ولهذا الجهاز فقط ← المستخدم يلصقه ويختار كلمة سر جديدة. بعد النجاح تُستبدل النسخة بنسخة
جديدة فيصبح الكود القديم بلا قيمة. البيانات نفسها لا تتغيّر (نفس مفتاح البيانات)."""
import json, os

from zkapp import licformat as lf


def path(key_file):
    return key_file + ".rec"


def _ctx():
    from zkapp import license as lic
    return lic._pub(), lic.machine_id()


def _load(key_file):
    try:
        return json.load(open(path(key_file), encoding="utf-8"))
    except (OSError, ValueError):
        return None


def ensure(key_file, master, pub=None, mid=None, force=False):
    """يحفظ/يحدّث نسخة الاسترجاع. لا يرمي أبداً (فتح البرنامج أهم من النسخة). يرجع True إن كانت النسخة جاهزة."""
    try:
        if pub is None or mid is None:
            p, m = _ctx()
            pub, mid = pub or p, mid or m
        if pub is None or not master:
            return False
        cur = _load(key_file)
        if not force and cur and cur.get("v") == 1 and cur.get("mid") == lf.fmt_mid(lf.mid_bytes(mid)) and cur.get("kid") == lf.pub_key_id(pub):
            return True
        esc = lf.rec_escrow(pub, master, mid)
        tmp = path(key_file) + ".tmp"
        os.makedirs(os.path.dirname(os.path.abspath(tmp)), exist_ok=True)
        open(tmp, "w", encoding="utf-8").write(json.dumps(esc))
        os.replace(tmp, path(key_file))
        return True
    except Exception:
        return False


def available(key_file, mid=None):
    cur = _load(key_file)
    if not cur:
        return False
    try:
        return cur.get("mid") == lf.fmt_mid(lf.mid_bytes(mid or _ctx()[1]))
    except Exception:
        return False


def request_token(key_file, mid=None):
    cur = _load(key_file)
    if not cur:
        raise ValueError("لا توجد نسخة استرجاع على هذا الجهاز")
    return lf.rec_request_token(mid or _ctx()[1], cur)


def request_mail(token, mid, pc=""):
    """نص رسالة البريد للمالك (يتعرّف عليها مدير التراخيص تلقائياً)."""
    return "\r\n".join(["طلب استرجاع كلمة سر قاعدة البيانات - AUREX HR PRO", "-" * 40, "[ZK-REC-REQ]", token, "",
                        "Machine: " + mid, "PC: " + (pc or ""), "-" * 40, "الرجاء إصدار كود الاسترجاع لهذا الجهاز."])


def recover(key_file, code_text, new_pw, pub=None, mid=None, today=None):
    """يتحقق من كود المالك، يفك نسخة المفتاح، يضع كلمة السر الجديدة، ويستبدل النسخة. يرجع مفتاح البيانات.
    يرمي ValueError برسالة عربية واضحة."""
    from . import dbpass
    bad = dbpass.check_strength(new_pw)
    if bad:
        raise ValueError(bad)
    if pub is None or mid is None:
        p, m = _ctx()
        pub, mid = pub or p, mid or m
    if pub is None:
        raise ValueError("النسخة غير مجهّزة بمفتاح المالك")
    esc = _load(key_file)
    if not esc:
        raise ValueError("لا توجد نسخة استرجاع على هذا الجهاز")
    try:
        w = lf.verify_reccode(code_text, pub, mid, today)
        master = lf.rec_open(esc, w, mid)
    except lf.LicError as e:
        raise ValueError(str(e))
    dbpass.create(key_file, new_pw, master)
    ensure(key_file, master, pub, mid, force=True)
    return master
