# -*- coding: utf-8 -*-
"""100.23.0 — اتصال البرنامج بالتحكم السحابي للمالك (برنامج التفعيل 100.18).

• يجلب control.json الموقّع كل «check_hours» (افتراضي 6 ساعات) ويحفظ آخر نسخة صالحة — يرفض أي ملف غير موقّع أو أقدم.
• الحالة: يعمل / مجمّد / ملغى / انتهت فترة السماح بلا إنترنت. المجمّد وانتهاء السماح يقفلان الشاشات فقط:
  سحب البصمات وخدمة الجوال والخدمة على السيرفر تستمر، ولا يُحذف أي شيء.
• فترة السماح لا تُطبَّق إلا على نسخة نجح اتصالها مرة على الأقل (نسخ الشركات المعزولة عن الإنترنت لا تتأثر)،
  وكود تفعيل جديد من المالك (حتى بدون إنترنت عبر QR) يعيد فتحها فوراً.
• نبضة مختومة للمالك: النسخة، عدد الموظفين والأجهزة، آخر فتح — بلا أسماء ولا بيانات موظفين.
• تذاكر الدعم من داخل البرنامج، وردود المالك تصل مشفّرة ولا يقرؤها غير هذا البرنامج."""
import json
import platform
import time
from datetime import date, datetime

from zkapp import cloudctl as cc, license as lic

RAW = "https://raw.githubusercontent.com/osamazidanee-lab/AUREX-HR-PRO-Releases/main/" + cc.CONTROL_FILE
SECTION_FEATURE = {"ask": "ask", "predict": "predict", "roster": "roster", "esign": "esign", "units": "units", "emplink": "mobile", "mgrlink": "mobile", "iphone": "mobile",
                   "appctl": "mobile", "network": "network", "netdiag": "network"}


def _g(lc, k, d=""):
    try:
        return lc._get(k, d)
    except Exception:
        return d


def _p(lc, k, v):
    try:
        lc._put(k, v)
    except Exception:
        pass


def _doc(lc):
    try:
        return json.loads(_g(lc, "ctl_doc", "") or "null")
    except ValueError:
        return None


def serial(lc):
    return ((getattr(lc, "info", None) or {}).get("serial") or "").upper()


def code(lc):
    try:
        return lc._read()
    except Exception:
        return ""


def fetch(lc, opener=None, timeout=8):
    """يجلب ويتحقق ويحفظ. يرجع True لو نجح الاتصال (حتى لو الملف نفسه لم يتغير)."""
    import urllib.request
    op = opener or urllib.request.urlopen
    try:
        with op(urllib.request.Request(RAW + "?t=%d" % int(time.time() // 300), headers={"User-Agent": "AUREX-HR-PRO", "Cache-Control": "no-cache"}), timeout=timeout) as r:
            doc = json.loads(r.read().decode("utf-8"))
    except Exception:
        return False
    doc = cc.verify(doc, lic._pub())
    if not doc:
        return False
    old = _doc(lc)
    if not old or str(doc.get("ts", "")) >= str(old.get("ts", "")):
        _p(lc, "ctl_doc", json.dumps(doc, ensure_ascii=False))
    _p(lc, "ctl_ok_at", int(time.time())); _p(lc, "ctl_ever", 1)
    return True


def state(lc, now=None):
    """(الحالة، رسالة) — active | frozen | revoked | grace | locked_offline."""
    doc = _doc(lc); s = serial(lc)
    st = cc.state(doc, s) if doc and s else "active"
    if st == "frozen":
        return "frozen", "النسخة موقوفة مؤقتاً من المالك، تواصل مع الدعم. البصمات مستمرة بالتسجيل وبياناتك محفوظة."
    if st == "revoked":
        return "revoked", "أُلغي ترخيص هذه النسخة من المالك."
    if doc and doc.get("enforce") and str(_g(lc, "ctl_ever", "")) == "1":
        grace = int(doc.get("grace_days") or cc.GRACE_DAYS)
        last = int(_g(lc, "ctl_ok_at", "0") or 0)
        days = ((now or time.time()) - last) / 86400.0
        if days > grace:
            return "locked_offline", "لم يتمكن البرنامج من التحقق من الترخيص منذ %d يوم. اتصل بالإنترنت ثم اضغط «إعادة التحقق»، أو أدخل كود تفعيل جديد." % int(days)
        if days > 1:
            return "grace", "بلا إنترنت منذ %d يوم، متبقٍ %d من %d أيام السماح" % (int(days), max(0, grace - int(days)), grace)
    return "active", ""


def locked(lc):
    return state(lc)[0] in ("frozen", "locked_offline")


def allowed(lc, section):
    f = SECTION_FEATURE.get(section)
    if not f:
        return True
    return cc.smart_allowed(_doc(lc), serial(lc), f)


def check_hours(lc):
    doc = _doc(lc)
    return max(1, int((doc or {}).get("check_hours") or cc.CHECK_HOURS))


def mark_opened(lc):
    _p(lc, "ctl_opened", date.today().isoformat())


def heartbeat(lc, repo, version, opener=None):
    s = serial(lc)
    if not s:
        return False
    try:
        emp = len(repo.employees()); dev = len(repo.devices())
    except Exception:
        emp = dev = None
    seen = [r["id"] for r in replies(lc)]
    data = {"ver": version, "emp": emp, "dev": dev, "os": platform.platform()[:60], "opened": _g(lc, "ctl_opened", ""), "seen": seen[-20:]}
    try:
        return cc.post(lic._pub(), cc.seal(lic._pub(), s, code(lc), "hb", data), opener=opener)
    except Exception:
        return False


def send_ticket(lc, subject, text, version, err="", opener=None):
    s = serial(lc)
    if not s:
        raise ValueError("البرنامج غير مفعّل")
    subject, text = str(subject or "").strip()[:120], str(text or "").strip()[:2500]
    if not subject or not text:
        raise ValueError("اكتب عنوان المشكلة ووصفها")
    data = {"subject": subject, "text": text, "ver": version, "os": platform.platform()[:60], "err": str(err or "")[-900:]}
    ok = cc.post(lic._pub(), cc.seal(lic._pub(), s, code(lc), "sup", data), opener=opener)
    if ok:
        mine = json.loads(_g(lc, "sup_mine", "[]") or "[]")
        mine.append({"t": datetime.now().strftime("%Y-%m-%d %H:%M"), "subject": subject, "text": text}); _p(lc, "sup_mine", json.dumps(mine[-30:], ensure_ascii=False))
    return ok


def replies(lc):
    """ردود المالك المفكوكة لهذا البرنامج (من آخر ملف تحكم + المحفوظة سابقاً)."""
    keep = json.loads(_g(lc, "sup_replies", "[]") or "[]")
    have = {r["id"] for r in keep}
    e = cc.entry(_doc(lc), serial(lc)) or {}
    for m in e.get("msg") or []:
        if m.get("id") in have:
            continue
        t = cc.dec_for(code(lc), m.get("m"))
        if t:
            keep.append({"id": m["id"], "t": m.get("t", ""), "text": t}); have.add(m["id"])
    keep = keep[-50:]
    _p(lc, "sup_replies", json.dumps(keep, ensure_ascii=False))
    return keep


def mine(lc):
    try:
        return json.loads(_g(lc, "sup_mine", "[]") or "[]")
    except ValueError:
        return []


def error_tail(n=900):
    import os
    d = os.environ.get("ZK_DESK_DIR") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4")
    for name in ("errors.log", "error.log", "aurex.log"):
        try:
            return open(os.path.join(d, name), encoding="utf-8", errors="replace").read()[-n:]
        except OSError:
            continue
    return ""
