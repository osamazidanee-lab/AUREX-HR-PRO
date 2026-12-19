"""التعامل مع أجهزة Hikvision عبر واجهة ISAPI (HTTP/HTTPS + Digest Auth)، كبديل عن بروتوكول ZKTeco المباشر
الذي تستخدمه zkdevice.py. تتبع هذه الواجهة النهايات القياسية الموثّقة من Hikvision:

  - GET  /ISAPI/System/deviceInfo                      معلومات الجهاز (الاسم/الموديل/السيريال)
  - GET  /ISAPI/System/time                             وقت الجهاز
  - PUT  /ISAPI/System/time                             ضبط وقت الجهاز
  - POST /ISAPI/AccessControl/UserInfo/Search            سحب قائمة المستخدمين (صفحات)
  - POST /ISAPI/AccessControl/UserInfo/Record            إضافة/تحديث مستخدم
  - POST /ISAPI/AccessControl/AcsEvent                   سحب أحداث الدخول/الخروج (بصمة/وجه/بطاقة) ضمن مدى زمني

⚠️ ملاحظة مهمة: هذا السائق مبني على التوثيق الرسمي لواجهة ISAPI ولم يُختبر بعد على جهاز Hikvision حقيقي
(لا يتوفر جهاز فعلي هنا للتجربة عليه). قبل الاعتماد عليه بالإنتاج: جرّبه على جهازك الفعلي من شاشة
"أجهزة البصمة" (فحص الاتصال)، وأبلغ المطوّر بأي رسالة خطأ أو اختلاف في صيغة الاستجابة ليُعدَّل بدقة.
بعض الطرز قد تحتاج تفعيل "ISAPI" من إعدادات الشبكة على الجهاز نفسه قبل أن يعمل هذا الاتصال.
"""
import json
import socket
import time
from datetime import datetime, timedelta

try:
    import requests
    from requests.auth import HTTPDigestAuth
except ImportError:          # يسمح بتشغيل الواجهة حتى لو المكتبة غير مثبتة بعد
    requests = None
    HTTPDigestAuth = None

HEADERS = {"Content-Type": "application/json"}


def _base(dev):
    port = int(dev.get("port") or 80)
    scheme = "https" if port == 443 else "http"
    return "%s://%s:%s" % (scheme, dev["ip"], port)


class _Session:
    """غلاف بسيط حول requests.Session؛ يُستبدل بكائن وهمي (factory) عند الاختبار بلا شبكة حقيقية."""

    def __init__(self, dev):
        if requests is None:
            raise RuntimeError("مكتبة requests غير مثبتة: أضفها من requirements.txt")
        self.dev = dev
        self.base = _base(dev)
        self.s = requests.Session()
        self.s.auth = HTTPDigestAuth(dev.get("http_user") or "", dev.get("http_pass") or "")

    def get(self, path, **kw):
        r = self.s.get(self.base + path, timeout=kw.pop("timeout", 8), **kw)
        r.raise_for_status()
        return r

    def post(self, path, body=None, **kw):
        r = self.s.post(self.base + path, data=json.dumps(body) if body is not None else None,
                         headers=HEADERS, timeout=kw.pop("timeout", 8), **kw)
        r.raise_for_status()
        return r

    def post_raw(self, path, data, ctype="application/xml", **kw):
        r = self.s.post(self.base + path, data=data, headers={"Content-Type": ctype}, timeout=kw.pop("timeout", 8), **kw)
        r.raise_for_status()
        return r

    def put(self, path, body=None, **kw):
        r = self.s.put(self.base + path, data=json.dumps(body) if body is not None else None,
                        headers=HEADERS, timeout=kw.pop("timeout", 8), **kw)
        r.raise_for_status()
        return r


def _conn(dev, factory=None):
    return (factory or _Session)(dev)


def _json(resp):
    try:
        return resp.json()
    except Exception:
        return {}


def test(dev, factory=None):
    """يرجع قائمة خطوات [(الاسم, نجح؟, الرسالة)] بنفس شكل zkdevice.test لتعمل بنفس شاشة الفحص."""
    steps = []
    t = time.time()
    if factory is None:
        try:
            socket.create_connection((dev["ip"], int(dev.get("port") or 80)), timeout=4).close()
            steps.append(("الوصول للشبكة", True, "المنفذ %s على %s مفتوح (%d ms)"
                          % (dev.get("port"), dev["ip"], (time.time() - t) * 1000)))
        except Exception as e:
            steps.append(("الوصول للشبكة", False,
                          "لا يمكن الوصول إلى %s:%s (%s). تحقق من الـ IP والكابل وأن الجهاز على نفس الشبكة."
                          % (dev["ip"], dev.get("port"), e.__class__.__name__)))
            return steps
    try:
        c = _conn(dev, factory)
    except Exception as e:
        steps.append(("الاتصال بالجهاز", False, "تعذّر: %s" % e))
        return steps
    try:
        r = c.get("/ISAPI/System/deviceInfo?format=json")
        steps.append(("الاتصال بالجهاز", True, "تم الاتصال بنجاح"))
        info = _json(r).get("DeviceInfo", {})
        if info:
            steps.append(("معلومات الجهاز", True, "الاسم: %s | الموديل: %s | السيريال: %s | الفيرموير: %s"
                          % (info.get("deviceName", "?"), info.get("model", "?"),
                             info.get("serialNumber", "?"), info.get("firmwareVersion", "?"))))
        else:
            steps.append(("معلومات الجهاز", False, "تم الاتصال لكن تعذّرت قراءة معلومات الجهاز من الاستجابة"))
    except Exception as e:
        code = getattr(getattr(e, "response", None), "status_code", None)
        hint = " (تحقق من اسم المستخدم/كلمة المرور الخاصين بـ ISAPI)" if code == 401 else ""
        steps.append(("الاتصال بالجهاز", False, "تعذّر: %s%s" % (e, hint)))
        return steps
    try:
        rt = c.get("/ISAPI/System/time?format=json")
        tj = _json(rt).get("Time", {})
        local = tj.get("localTime", "")
        diff_msg = "وقت الجهاز: %s" % local if local else "تم الاتصال لكن تعذّرت قراءة الوقت من الاستجابة"
        steps.append(("ساعة الجهاز", bool(local), diff_msg))
    except Exception as e:
        steps.append(("ساعة الجهاز", False, "تعذّرت قراءة الوقت: %s" % e))
    return steps


def device_name(dev, factory=None):
    """يسحب اسم الجهاز كما هو مضبوط عليه نفسه (deviceName) عبر ISAPI، لتعبئة حقل الاسم تلقائياً بدل الكتابة
    اليدوية. يرجع None لو تعذّر الاتصال أو ما كان في اسم."""
    c = _conn(dev, factory)
    try:
        info = _json(c.get("/ISAPI/System/deviceInfo?format=json")).get("DeviceInfo", {})
        return (info.get("deviceName") or "").strip() or None
    except Exception:
        return None


# ------------------------------------------------------------------ مستخدمون
class _HikUser:
    """شكل موحّد يطابق واجهة pyzk (user_id/name/card/uid) ليُعاد استخدام zkdevice.upsert_users دون تكرار."""

    def __init__(self, d):
        self.user_id = str(d.get("employeeNo", "")).strip()
        self.name = (d.get("name") or "").strip()
        cards = d.get("CardInfo") or []
        self.card = (cards[0].get("cardNo") if cards else "") or ""
        self.uid = 0


def _search_users(c, page=30):
    users, pos = [], 0
    while True:
        body = {"UserInfoSearchCond": {"searchID": "1", "searchResultPosition": pos, "maxResults": page}}
        j = _json(c.post("/ISAPI/AccessControl/UserInfo/Search?format=json", body)).get("UserInfoSearch", {})
        batch = j.get("UserInfo", []) or []
        users.extend(batch)
        pos += len(batch)
        total = int(j.get("numOfMatches", len(batch)) or 0)
        if not batch or pos >= total:
            break
    return users


def pull_users(repo, dev, overwrite=False, max_emp=0, factory=None):
    from . import zkdevice
    c = _conn(dev, factory)
    users = [_HikUser(u) for u in _search_users(c)]
    new, upd, sk = zkdevice.upsert_users(repo, users, overwrite, max_emp, dev.get("name_lang") or "auto")   # 100.51.1: لغة الاسم من إعداد الجهاز متل ZKTeco
    return {"total": len(users), "new": new, "updated": upd, "skipped": sk}


def push_users(repo, dev, factory=None, codes=None):
    """يرسل الموظفين النشطين (رقم + اسم) إلى الجهاز عبر UserInfo/Record.
    البصمة/الوجه نفسه يُسجَّل على الجهاز مباشرة، تماماً كما هو الحال مع ZKTeco."""
    c = _conn(dev, factory)
    emps, sent, skipped = repo.employees(), 0, []
    if codes is not None:
        emps = [e for e in emps if e["code"] in {str(x) for x in codes}]
    for e in emps:
        code = str(e.get("code") or "").strip()
        if not code:
            continue
        full = (e.get("name_en") or e.get("name_ar") or code)[:32]
        body = {"UserInfo": {
            "employeeNo": code, "name": full, "userType": "normal",
            "Valid": {"enable": True, "beginTime": "2020-01-01T00:00:00", "endTime": "2037-12-31T23:59:59"},
        }}
        try:
            c.post("/ISAPI/AccessControl/UserInfo/Record?format=json", body)
            sent += 1
        except Exception:
            skipped.append(code)
    return {"sent": sent, "skipped": skipped, "truncated": []}


def delete_users(dev, emps, factory=None):
    """حذف موظفين من جهاز Hikvision (UserInfo/Delete) — يحذف معهم بصماتهم/وجوههم المسجّلة على الجهاز."""
    codes = [str(e.get("code") or "").strip() for e in emps if str(e.get("code") or "").strip()]
    if not codes:
        return {"deleted": 0, "failed": []}
    c = _conn(dev, factory)
    try:
        c.put("/ISAPI/AccessControl/UserInfo/Delete?format=json",
              {"UserInfoDelCond": {"EmployeeNoList": [{"employeeNo": x} for x in codes]}})
        return {"deleted": len(codes), "failed": []}
    except Exception as ex:
        return {"deleted": 0, "failed": [(x, str(ex)[:80]) for x in codes]}


# ------------------------------------------------------------------ أحداث الحضور
class _HikPunch:
    def __init__(self, d):
        self.user_id = str(d.get("employeeNoString") or d.get("employeeNo") or "").strip()
        t = d.get("time", "")
        try:
            self.timestamp = datetime.strptime(t[:19], "%Y-%m-%dT%H:%M:%S")
        except Exception:
            self.timestamp = None
        self.status = 0
        from .punchkinds import HIK_STATUS, DEFAULT
        st = str(d.get("attendanceStatus") or d.get("label") or "").replace("_", "").replace(" ", "").lower()
        self.punch = HIK_STATUS.get(st, DEFAULT)      # 100.26.0: كانت دائماً 0 فتضيع الاستراحة والإذن


def _search_events(c, start, end, page=30):
    events, pos = [], 0
    while True:
        body = {"AcsEventCond": {"searchID": "1", "searchResultPosition": pos, "maxResults": page,
                                  "major": 5, "minor": 0, "startTime": start, "endTime": end}}
        j = _json(c.post("/ISAPI/AccessControl/AcsEvent?format=json", body)).get("AcsEvent", {})
        batch = j.get("InfoList", []) or []
        events.extend(batch)
        pos += len(batch)
        total = int(j.get("totalMatches", len(batch)) or 0)
        if not batch or pos >= total:
            break
    return events


def collect(repo, dev, max_emp=0, factory=None):
    """سحب الأحداث منذ آخر سحب ناجح (أو آخر 7 أيام، بحد أقصى 60 يوماً لتفادي ردود ضخمة) + مستخدمي الجهاز، وحفظها."""
    from . import zkdevice
    t0 = time.time()
    c = _conn(dev, factory)
    end = datetime.now()
    try:        # من آخر سحب ناجح ناقص يوم (جهاز انقطع أكثر من أسبوع لا تضيع بصماته)، بحد أقصى 60 يوماً؛ وإلا آخر 7 أيام
        start = datetime.strptime(str(dev.get("last_sync") or "")[:19], "%Y-%m-%d %H:%M:%S") - timedelta(days=1)
        start = min(max(start, end - timedelta(days=60)), end - timedelta(days=1))
    except ValueError:
        start = end - timedelta(days=7)
    # 100.51.1: الوقت المحلي مع فرق التوقيت الحقيقي للجهاز (مش «+00:00» — كان يزيح نافذة البحث بفرق التوقيت)
    fmt = lambda d: (d if d.tzinfo else d.astimezone()).isoformat(timespec="seconds")
    atts = [_HikPunch(e) for e in _search_events(c, fmt(start), fmt(end))]
    rows = [(a.user_id, a.timestamp.strftime("%Y-%m-%d %H:%M:%S"), a.status, a.punch)
            for a in atts if a.user_id and a.timestamp]
    with zkdevice.STORE_LOCK:                                # 100.39.1: الحفظ واحد ورا التاني لما تنسحب عدة أجهزة بالتوازي
        pr = zkdevice.store_punches(repo, dev, rows)
    users = [_HikUser(u) for u in _search_users(c)]
    with zkdevice.STORE_LOCK:
        nu, uu, sk = zkdevice.upsert_users(repo, users, False, max_emp, dev.get("name_lang") or "auto")
        made, sk2 = zkdevice.ensure_from_punches(repo, rows, max_emp)   # 100.51.1: بصمة لرقم مش بقائمة الجهاز = موظف جديد (متل ZKTeco)
        nu += made; sk += sk2
    try:
        info = _json(c.get("/ISAPI/System/deviceInfo?format=json")).get("DeviceInfo", {})
        serial = info.get("serialNumber", "")
    except Exception:
        serial = ""
    repo.mark_synced(dev["id"], serial)
    secs = round(time.time() - t0, 1)
    if pr["door"]:
        return {"door": True, "count": pr["count"], "users": len(users), "new_users": nu, "skipped": sk, "seconds": secs}
    return {"door": False, "new": pr["new"], "kinds": pr.get("kinds", {}), "total": len(rows), "users": len(users), "new_users": nu, "skipped": sk, "seconds": secs}


def set_time(dev, factory=None):
    c = _conn(dev, factory)
    body = {"Time": {"timeMode": "manual", "localTime": datetime.now().astimezone().isoformat(timespec="seconds")}}   # 100.51.1: كان «+00:00» فالجهاز يقدّم ساعته بفرق التوقيت (+2/+3) بكل مزامنة
    c.put("/ISAPI/System/time?format=json", body)


# ------------------------------------------------------------------ تسجيل البصمة/الوجه/الكارت/كلمة المرور من البرنامج
# 100.39.1: قبل كانت كل هاي ترجع «غير مدعوم لأجهزة Hikvision». هلق كبسة الزر بتفتح على شاشة الجهاز نفسه وضع التقاط
# الإصبع أو الوجه أو قراءة الكارت (نهايات ISAPI الرسمية للتحكم بالدخول)، والنتيجة بتنحفظ للموظف على الجهاز.
# ⚠️ مثل باقي هالملف: مبنية على التوثيق الرسمي وما انجرّبت على جهاز Hikvision حقيقي.
XMLNS = "http://www.isapi.org/ver20/XMLSchema"


def _tag(text, name):
    import re
    m = re.search(r"<(?:\w+:)?%s>(.*?)</(?:\w+:)?%s>" % (name, name), text or "", re.S)
    return m.group(1).strip() if m else ""


def _text(resp):
    try:
        return resp.text or ""
    except Exception:
        return ""


def _err(ex):
    code = getattr(getattr(ex, "response", None), "status_code", None)
    if code == 401:
        return "اسم المستخدم أو كلمة مرور ISAPI غير صحيحة. صحّحهما من «تعديل الجهاز»."
    if code in (403, 404, 501) or "notSupport" in str(ex):
        return "هذا الطراز لا يدعم هذه العملية من البرنامج، نفّذها من لوحة الجهاز."
    if "timed out" in str(ex).lower() or "timeout" in str(ex).lower():
        return "لم يصل شيء من الجهاز خلال المهلة، تأكد أن الموظف وقف عند الجهاز."
    return str(ex) or "خطأ غير معروف"


def _ensure_user(c, emp):
    """يتأكد إن الموظف موجود على الجهاز (UserInfo/Record) — الالتقاط والحفظ بيحتاجوا رقمه مسجّل."""
    code = str(emp["code"]).strip()
    try:
        j = _json(c.post("/ISAPI/AccessControl/UserInfo/Search?format=json", {"UserInfoSearchCond": {
            "searchID": "1", "searchResultPosition": 0, "maxResults": 1, "EmployeeNoList": [{"employeeNo": code}]}}))
        if int((j.get("UserInfoSearch") or {}).get("numOfMatches") or 0):
            return
    except Exception:
        pass
    full = (emp.get("name_en") or emp.get("name_ar") or code)[:32]
    try:
        c.post("/ISAPI/AccessControl/UserInfo/Record?format=json", {"UserInfo": {
            "employeeNo": code, "name": full, "userType": "normal",
            "Valid": {"enable": True, "beginTime": "2020-01-01T00:00:00", "endTime": "2037-12-31T23:59:59"}}})
    except Exception:
        pass                                   # غالباً موجود أصلاً (employeeNoAlreadyExist)


def enroll_employee(repo, dev, emp, finger=0, factory=None, wait=60, sleep=None):
    from .zkdevice import FACE_ID
    code = str(emp["code"]).strip()
    try:
        c = _conn(dev, factory)
        _ensure_user(c, emp)
        if int(finger) == FACE_ID:
            return _enroll_face(c, code, wait, sleep)
        return _enroll_finger(c, code, int(finger), wait)
    except Exception as ex:
        return {"ok": False, "msg": _err(ex)}


def _enroll_finger(c, code, finger, wait):
    """الجهاز بيعرض «ضع إصبعك» وبيرجّع قالب البصمة، وبعدين منحفظه للموظف (FingerPrintDownload)."""
    no = finger + 1                                   # Hikvision بترقّم الأصابع من 1 لـ 10
    xml = ('<CaptureFingerPrintCond version="2.0" xmlns="%s"><fingerNo>%d</fingerNo></CaptureFingerPrintCond>' % (XMLNS, no))
    t = _text(c.post_raw("/ISAPI/AccessControl/CaptureFingerPrint", xml, timeout=wait + 5))
    data = _tag(t, "fingerData")
    if not data:
        return {"ok": False, "msg": "لم تصل بصمة من الجهاز خلال المهلة."}
    j = _json(c.post("/ISAPI/AccessControl/FingerPrintDownload?format=json", {"FingerPrintCfg": {
        "employeeNo": code, "enableCardReader": [1], "fingerPrintID": no, "deleteFingerPrint": False,
        "fingerType": "normalFP", "fingerData": data}}))
    st = j.get("statusCode")
    if st not in (None, 1, "1"):
        return {"ok": False, "msg": "الجهاز رفض حفظ البصمة (%s)." % (j.get("subStatusCode") or j.get("statusString") or st)}
    return {"ok": True, "uid": 0, "msg": ""}


def _enroll_face(c, code, wait, sleep=None):
    """الجهاز بيفتح الكاميرا وشاشة «انظر للجهاز»؛ منكرر الطلب لحد ما يكمل الالتقاط (captureProgress=100)،
    وبعدين منربط الصورة الملتقطة بالموظف بمكتبة الوجوه (FaceDataRecord)."""
    xml = ('<CaptureFaceDataCond version="2.0" xmlns="%s"><captureInfrared>false</captureInfrared>'
           '<dataType>url</dataType></CaptureFaceDataCond>' % XMLNS)
    sleep = sleep or time.sleep
    url, t0 = "", time.time()
    while time.time() - t0 < wait:
        t = _text(c.post_raw("/ISAPI/AccessControl/CaptureFaceData", xml, timeout=wait + 5))
        url = _tag(t, "faceDataUrl")
        if url:
            break
        prog = _tag(t, "captureProgress")
        if prog and prog != "0" and prog != "100":
            sleep(1); continue
        if prog == "100":
            break
        sleep(1)
    if not url:
        return {"ok": False, "msg": "لم يُلتقط وجه خلال المهلة. اطلب من الموظف الوقوف أمام الكاميرا بإضاءة جيدة."}
    j = _json(c.post("/ISAPI/Intelligent/FDLib/FaceDataRecord?format=json",
                     {"faceLibType": "blackFD", "FDID": "1", "FPID": code, "faceURL": url}))
    st = j.get("statusCode")
    if st not in (None, 1, "1"):
        return {"ok": False, "msg": "الجهاز رفض حفظ الوجه (%s)." % (j.get("subStatusCode") or j.get("statusString") or st)}
    return {"ok": True, "uid": 0, "msg": ""}


def set_password(dev, emp, pw, factory=None):
    """كلمة مرور الموظف على الجهاز: بيكتب رقمه على الجهاز وبعدين الجهاز بيطلب كلمة المرور."""
    try:
        c = _conn(dev, factory)
        _ensure_user(c, emp)
        c.put("/ISAPI/AccessControl/UserInfo/Modify?format=json",
              {"UserInfo": {"employeeNo": str(emp["code"]).strip(), "password": pw}})
        return {"ok": True, "uid": 0, "cleared": not pw}
    except Exception as ex:
        return {"ok": False, "msg": _err(ex)}


def set_card(dev, emp, card, factory=None):
    code = str(emp["code"]).strip()
    if not card:
        return {"ok": False, "sent": 0, "msg": "اكتب رقم الكارت."}
    try:
        c = _conn(dev, factory)
        _ensure_user(c, emp)
        body = {"CardInfo": {"employeeNo": code, "cardNo": str(card), "cardType": "normalCard"}}
        try:
            c.post("/ISAPI/AccessControl/CardInfo/Record?format=json", body)
        except Exception:
            c.put("/ISAPI/AccessControl/CardInfo/Modify?format=json", body)   # الكارت موجود أصلاً: تحديث
        return {"ok": True, "sent": 1, "skipped": [], "truncated": []}
    except Exception as ex:
        return {"ok": False, "sent": 0, "msg": _err(ex)}


def capture_card(dev, wait=30, factory=None):
    """الجهاز بيستنى الموظف يقرّب كارته من القارئ، وبيرجّع رقمه."""
    try:
        c = _conn(dev, factory)
        no = str((_json(c.get("/ISAPI/AccessControl/CaptureCardInfo?format=json", timeout=wait + 5)).get("CardInfo") or {}).get("cardNo") or "").strip()
        if not no:
            return {"ok": False, "msg": "لم تُقرأ بطاقة خلال المهلة."}
        return {"ok": True, "card": no}
    except Exception as ex:
        return {"ok": False, "msg": _err(ex)}

