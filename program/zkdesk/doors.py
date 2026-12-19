"""101: التحكم بالأبواب عن بُعد (فتح، إبقاء مفتوح، قفل، حالة الباب، فحص الاتصال) لأجهزة Hikvision وDahua وZKTeco.

لكل ماركة سائق بنفس الواجهة:
  open_door(dev, door=1, seconds=None)   فتح مؤقت للباب
  set_mode(dev, mode, door=1)            mode من MODES: open / close / always_open / always_closed / normal
  status(dev, door=1)                    {"online", "state", "detail"}؛ state من STATES
  test(dev, door=1, open=False)          [(اسم الخطوة, نجحت؟, الرسالة)]

الدوال العامة بأسفل الملف (open_door/set_mode/status/test) تختار السائق حسب brand الجهاز، وتسجّل كل أمر على الباب
بسجل التدقيق (من نفّذ، الجهاز، الباب، العملية، النتيجة) لما يُمرَّر repo. كلها تحجب (شبكة)، فالواجهة تناديها
من خيط خلفي (pages.run_bg).

النهايات المستعملة:
  Hikvision (ISAPI):  PUT /ISAPI/AccessControl/RemoteControl/door/{n}   (cmd: open|close|alwaysOpen|alwaysClose)
                      GET /ISAPI/AccessControl/AcsWorkStatus?format=json
  Dahua (CGI):        GET /cgi-bin/accessControl.cgi?action=openDoor|closeDoor|getDoorStatus&channel={n}
                      GET /cgi-bin/configManager.cgi?action=setConfig&AccessControl[{n-1}].State=Open|Close|Normal
  ZKTeco (pyzk):      unlock(time=ثواني)

ملاحظة: مبنية على التوثيق الرسمي لكل ماركة ولم تُجرَّب بعد على كل الموديلات؛ تفسير الحالة متسامح (أي قيمة غير
معروفة تُعرض «غير معروفة» بدل التخمين).
"""
import re
import socket
from datetime import datetime

try:
    import requests
    from requests.auth import HTTPDigestAuth
except ImportError:          # الواجهة تبقى تعمل بلا المكتبة؛ الأوامر ترجع رسالة واضحة
    requests = None
    HTTPDigestAuth = None

PERM = "doors.control"                     # صلاحية التحكم بالأبواب (تُسجَّل بـ perms.GROUPS عند الدمج)
PERM_LABEL = "فتح الأبواب والتحكم بها عن بُعد"
BRANDS = ("zkteco", "hikvision", "dahua")
BRAND_NAMES = {"zkteco": "ZKTeco", "hikvision": "Hikvision", "dahua": "Dahua"}
TIMEOUT = 5
DOOR_FLAG_KEY = "doors_ctl_ids"            # أرقام أجهزة حضور تتحكم بباب أيضاً (مفصولة بفواصل)
DOOR_COUNT_KEY = "door_count_%s"           # عدد الأبواب على الجهاز (الافتراضي 1)

MODES = ("open", "close", "always_open", "always_closed", "normal")
ACTIONS = {"open": "فتح الباب", "close": "قفل الباب", "always_open": "إبقاء الباب مفتوحاً",
           "always_closed": "قفل دائم", "normal": "إعادة الباب للوضع العادي", "test": "فحص الاتصال"}

STATES = {"closed": "مغلق", "open": "مفتوح", "held": "مفتوح دائماً", "forced": "يوجد خلل في الباب",
          "offline": "غير متصل", "unknown": "الحالة غير معروفة"}

METHODS = {"face": "الوجه", "finger": "البصمة", "palm": "كف اليد", "card": "الكرت",
           "pin": "الرمز السري", "qr": "رمز QR", "remote": "فتح عن بُعد"}

# رسائل موحّدة (سبب واضح + ما يجب فعله)
MSG_OFFLINE = "تعذّر الاتصال بالجهاز. تأكد أنه يعمل ومتصل بالشبكة ثم أعد المحاولة."
MSG_AUTH = "اسم المستخدم أو كلمة المرور الخاصة بالجهاز غير صحيحة. صحّحهما من شاشة أجهزة البصمة ثم أعد المحاولة."
MSG_ZK_AUTH = "كلمة سر الاتصال بالجهاز غير صحيحة. صحّحها من شاشة أجهزة البصمة ثم أعد المحاولة."
MSG_UNSUPPORTED = "هذا الجهاز لا يدعم هذه العملية من البرنامج. نفّذها من لوحة الجهاز نفسه."
MSG_ZK_ONLY_OPEN = "هذا الموديل يدعم الفتح المؤقت فقط."
MSG_NO_LIB = "مكتبة الاتصال بالأجهزة غير مثبتة. أعد تثبيت البرنامج ثم حاول مرة أخرى."
MSG_REFUSED = "رفض الجهاز الأمر. تأكد أن الجهاز موصول بقفل باب وأن رقم الباب صحيح."
MSG_BAD_MODE = "عملية غير معروفة على الباب."
MSG_DENIED = "ليس لديك صلاحية التحكم بالأبواب. اطلبها من مدير النظام."


class DoorError(Exception):
    """خطأ برسالة عربية جاهزة للعرض."""


def brand_of(dev):
    b = str((dev or {}).get("brand") or "zkteco").strip().lower()
    return b if b in BRANDS else "zkteco"


def _http_status(ex):
    return getattr(getattr(ex, "response", None), "status_code", None)


def _is_net_error(ex):
    if isinstance(ex, (socket.timeout, TimeoutError, ConnectionError)):
        return True
    if requests is not None and isinstance(ex, (requests.ConnectionError, requests.Timeout)):
        return True
    n = ex.__class__.__name__.lower()
    s = str(ex).lower()
    return any(k in n for k in ("timeout", "connection", "network")) or "timed out" in s or "refused" in s or "unreachable" in s


def friendly(ex):
    """رسالة عربية واضحة لأي خطأ من الأجهزة."""
    if isinstance(ex, DoorError):
        return str(ex)
    code = _http_status(ex)
    if code == 401:
        return MSG_AUTH
    if code in (403, 404, 405, 501):
        return MSG_UNSUPPORTED
    if code is not None and code >= 400:
        return MSG_REFUSED
    if _is_net_error(ex):
        return MSG_OFFLINE
    if "uth" in str(ex):                      # pyzk: Unauthenticated
        return MSG_ZK_AUTH
    return "تعذّر تنفيذ الأمر على الجهاز. أعد المحاولة، وإذا تكرر الخطأ افحص الاتصال بالجهاز."


def _ok(msg=""):
    return {"ok": True, "msg": msg}


def _fail(msg):
    return {"ok": False, "msg": msg}


def _st(online, state, detail=""):
    return {"online": bool(online), "state": state if state in STATES else "unknown", "detail": detail or STATES.get(state, "")}


def _int(v):
    try:
        return int(str(v).strip())
    except (TypeError, ValueError):
        return None


# ====================================================================== Hikvision (ISAPI)
class HikDriver:
    XMLNS = "http://www.isapi.org/ver20/XMLSchema"
    CMDS = {"open": "open", "close": "close", "always_open": "alwaysOpen", "always_closed": "alwaysClose",
            "normal": "close"}                # الأمر close يعيد الباب للوضع العادي بعد alwaysOpen/alwaysClose

    def __init__(self, factory=None):
        self.factory = factory

    def _conn(self, dev):
        from . import hikdevice
        if self.factory is None and requests is None:
            raise DoorError(MSG_NO_LIB)
        return hikdevice._conn(dev, self.factory)

    def _put_xml(self, c, path, xml):
        put_raw = getattr(c, "put_raw", None)
        if callable(put_raw):
            return put_raw(path, xml, timeout=TIMEOUT)
        r = c.s.put(c.base + path, data=xml.encode("utf-8"), headers={"Content-Type": "application/xml"}, timeout=TIMEOUT)
        r.raise_for_status()
        return r

    def _cmd(self, dev, cmd, door):
        xml = ('<RemoteControlDoor version="2.0" xmlns="%s"><cmd>%s</cmd></RemoteControlDoor>' % (self.XMLNS, cmd))
        r = self._put_xml(self._conn(dev), "/ISAPI/AccessControl/RemoteControl/door/%d" % int(door), xml)
        txt = getattr(r, "text", "") or ""
        m = re.search(r"<statusCode>\s*(\d+)\s*</statusCode>", txt)
        if m and m.group(1) not in ("0", "1"):
            sub = re.search(r"<subStatusCode>\s*([^<]+)</subStatusCode>", txt)
            if sub and "notsupport" in sub.group(1).lower():
                raise DoorError(MSG_UNSUPPORTED)
            raise DoorError(MSG_REFUSED)

    def open_door(self, dev, door=1, seconds=None):
        # مدة الفتح على Hikvision تُضبط من إعدادات الباب على الجهاز (الأمر لا يحمل مدة)
        self._cmd(dev, "open", door)
        return _ok("تم فتح الباب.")

    def set_mode(self, dev, mode, door=1):
        if mode not in self.CMDS:
            return _fail(MSG_BAD_MODE)
        self._cmd(dev, self.CMDS[mode], door)
        return _ok(_MODE_DONE[mode])

    @staticmethod
    def parse_status(j, door=1):
        """تفسير AcsWorkStatus. القيم حسب توثيق ISAPI:
        doorLockStatus: 0 مقفل، 1 مفتوح، 2 تماس، 3 قطع، 4 خلل
        doorStatus:     1 سكون، 2 مفتوح دائماً، 3 مغلق دائماً، 4 عادي
        magneticStatus: 0 مغلق، 1 مفتوح، 2 تماس، 3 قطع، 4 خلل
        أي قيمة أخرى أو ناقصة = غير معروفة."""
        ws = (j or {}).get("AcsWorkStatus") if isinstance(j, dict) else None
        if not isinstance(ws, dict):
            return _st(True, "unknown", "لم يرسل الجهاز حالة الباب.")
        i = max(0, int(door) - 1)

        def pick(key):
            arr = ws.get(key)
            if isinstance(arr, list):
                return _int(arr[i]) if i < len(arr) else None
            return _int(arr) if arr is not None and i == 0 else None

        lock, mode, mag = pick("doorLockStatus"), pick("doorStatus"), pick("magneticStatus")
        if mag in (2, 3, 4) or lock in (2, 3, 4):
            return _st(True, "forced", "إنذار من حساس الباب أو القفل. افحص الباب والتوصيلات.")
        if mode == 2:
            return _st(True, "held", "الباب مضبوط على البقاء مفتوحاً حتى يُعاد للوضع العادي.")
        if mag == 1 or lock == 1:
            return _st(True, "open", "الباب مفتوح الآن.")
        if mode == 3:
            return _st(True, "closed", "الباب مقفل دائماً حتى يُعاد للوضع العادي.")
        if mag == 0 or lock == 0:
            return _st(True, "closed", "الباب مغلق.")
        return _st(True, "unknown", "متصل، لكن الجهاز لم يرسل حالة الباب.")

    def status(self, dev, door=1):
        try:
            c = self._conn(dev)
            r = c.get("/ISAPI/AccessControl/AcsWorkStatus?format=json", timeout=TIMEOUT)
            try:
                j = r.json()
            except Exception:
                j = {}
            return self.parse_status(j, door)
        except Exception as ex:
            return _status_from_error(ex)

    def test(self, dev, door=1, open=False):
        steps = []
        try:
            c = self._conn(dev)
            r = c.get("/ISAPI/System/deviceInfo?format=json", timeout=TIMEOUT)
            try:
                info = (r.json() or {}).get("DeviceInfo") or {}
            except Exception:
                info = {}
            extra = (" (%s)" % info.get("model")) if info.get("model") else ""
            steps.append(("تسجيل الدخول للجهاز", True, "تم الاتصال وتسجيل الدخول بنجاح%s." % extra))
        except Exception as ex:
            steps.append(("تسجيل الدخول للجهاز", False, friendly(ex)))
            return steps
        return _test_tail(self, dev, door, open, steps)


# ====================================================================== Dahua (HTTP CGI)
class _DahuaHttp:
    """طلبات GET بمصادقة Digest، http أولاً ثم https إن لم يستجب الجهاز على http."""

    def __init__(self, dev, factory=None):
        if factory is None and requests is None:
            raise DoorError(MSG_NO_LIB)
        self.dev = dev
        port = int(dev.get("port") or 80)
        if port == 4370:                       # منفذ ZKTeco الافتراضي لا يخص Dahua
            port = 80
        host = str(dev.get("ip") or "").strip()
        self.bases = ["https://%s:%d" % (host, port)] if port == 443 else ["http://%s:%d" % (host, port), "https://%s:%d" % (host, port)]
        if factory is not None:
            self.s = factory(dev)
        else:
            self.s = requests.Session()
            self.s.auth = HTTPDigestAuth(dev.get("http_user") or "", dev.get("http_pass") or "")

    def get(self, path):
        last = None
        for base in self.bases:
            try:
                r = self.s.get(base + path, timeout=TIMEOUT)
            except Exception as ex:
                last = ex
                if _is_net_error(ex) or ex.__class__.__name__ in ("SSLError",):
                    continue
                raise
            r.raise_for_status()
            if base != self.bases[0]:
                self.bases = [base]            # الجهاز يعمل على https: لا نجرّب http بعدها
            return getattr(r, "text", "") or ""
        raise last


class DahuaDriver:
    CFG = {"always_open": "Open", "always_closed": "Close", "normal": "Normal"}

    def __init__(self, factory=None):
        self.factory = factory

    def _http(self, dev):
        return _DahuaHttp(dev, self.factory)

    @staticmethod
    def _expect_ok(txt):
        if not (txt or "").strip().upper().startswith("OK"):
            low = (txt or "").lower()
            if "not support" in low or "notsupport" in low:
                raise DoorError(MSG_UNSUPPORTED)
            raise DoorError(MSG_REFUSED)

    def open_door(self, dev, door=1, seconds=None):
        # مدة الفتح على Dahua تُضبط من إعدادات الباب على الجهاز
        self._expect_ok(self._http(dev).get(
            "/cgi-bin/accessControl.cgi?action=openDoor&channel=%d&UserID=101&Type=Remote" % int(door)))
        return _ok("تم فتح الباب.")

    def set_mode(self, dev, mode, door=1):
        h = self._http(dev)
        if mode == "open":
            return self.open_door(dev, door)
        if mode == "close":
            self._expect_ok(h.get("/cgi-bin/accessControl.cgi?action=closeDoor&channel=%d" % int(door)))
            return _ok(_MODE_DONE[mode])
        if mode in self.CFG:
            self._expect_ok(h.get("/cgi-bin/configManager.cgi?action=setConfig&AccessControl[%d].State=%s"
                                  % (int(door) - 1, self.CFG[mode])))
            return _ok(_MODE_DONE[mode])
        return _fail(MSG_BAD_MODE)

    @staticmethod
    def parse_status(txt):
        m = re.search(r"status\s*=\s*([A-Za-z]+)", txt or "")
        v = (m.group(1) if m else "").strip().lower()
        if v in ("close", "closed"):
            return _st(True, "closed", "الباب مغلق.")
        if v == "open":
            return _st(True, "open", "الباب مفتوح الآن.")
        if v == "break":
            return _st(True, "forced", "فُتح الباب بالقوة أو يوجد خلل في الحساس. افحص الباب.")
        return _st(True, "unknown", "متصل، لكن الجهاز لم يرسل حالة الباب.")

    def status(self, dev, door=1):
        try:
            return self.parse_status(self._http(dev).get("/cgi-bin/accessControl.cgi?action=getDoorStatus&channel=%d" % int(door)))
        except Exception as ex:
            return _status_from_error(ex)

    def test(self, dev, door=1, open=False):
        steps = []
        try:
            st = self.parse_status(self._http(dev).get("/cgi-bin/accessControl.cgi?action=getDoorStatus&channel=%d" % int(door)))
            steps.append(("تسجيل الدخول للجهاز", True, "تم الاتصال وتسجيل الدخول بنجاح."))
        except Exception as ex:
            if _http_status(ex) in (403, 404, 405, 501):     # يرد ويقبل الدخول لكن لا يدعم قراءة الحالة
                steps.append(("تسجيل الدخول للجهاز", True, "تم الاتصال بالجهاز."))
                st = _status_from_error(ex)
            else:
                steps.append(("تسجيل الدخول للجهاز", False, friendly(ex)))
                return steps
        known = st["state"] != "unknown"
        steps.append(("قراءة حالة الباب", known, ("حالة الباب: %s." % STATES[st["state"]]) if known else st["detail"]))
        if open:
            _test_open(self, dev, door, steps)
        return steps


# ====================================================================== ZKTeco (pyzk)
class ZkDriver:
    def __init__(self, factory=None):
        self.factory = factory

    def _conn(self, dev):
        from . import zkdevice
        # مهلة اتصال ZKTeco 30 ثانية: جهاز مطفأ كان يبقى «جارٍ الفحص» نصف دقيقة بدل مهلة الأبواب (5 ثوانٍ)
        if self.factory is None and not zkdevice.reachable(dev, TIMEOUT):
            raise ConnectionError("unreachable")
        return zkdevice._conn(dev, self.factory)

    @staticmethod
    def _bye(c):
        from . import zkdevice
        zkdevice._bye(c)

    def open_door(self, dev, door=1, seconds=None):
        c = None
        try:
            c = self._conn(dev)
            try:
                ok = c.unlock(time=int(seconds or 3))
            except Exception as ex:
                if _is_net_error(ex) or "uth" in str(ex):
                    raise
                raise DoorError(MSG_REFUSED)
            if ok is False:
                raise DoorError(MSG_REFUSED)
            return _ok("تم فتح الباب لمدة %d ثوانٍ." % int(seconds or 3))
        finally:
            if c is not None:
                self._bye(c)

    def set_mode(self, dev, mode, door=1):
        if mode == "open":
            return self.open_door(dev, door)
        if mode not in MODES:
            return _fail(MSG_BAD_MODE)
        return _fail(MSG_ZK_ONLY_OPEN)

    def status(self, dev, door=1):
        c = None
        try:
            c = self._conn(dev)
            return _st(True, "unknown", "متصل. هذا الموديل لا يرسل حالة حساس الباب.")
        except Exception as ex:
            return _status_from_error(ex)
        finally:
            if c is not None:
                self._bye(c)

    def test(self, dev, door=1, open=False):
        steps = []
        c = None
        try:
            c = self._conn(dev)
            name = ""
            try:
                name = str(c.get_device_name() or "").strip()
            except Exception:
                pass
            steps.append(("تسجيل الدخول للجهاز", True, "تم الاتصال وتسجيل الدخول بنجاح%s." % ((" (%s)" % name) if name else "")))
        except Exception as ex:
            steps.append(("تسجيل الدخول للجهاز", False, friendly(ex)))
            return steps
        finally:
            if c is not None:
                self._bye(c)
        steps.append(("قراءة حالة الباب", True, "متصل. هذا الموديل لا يرسل حالة حساس الباب، ويدعم الفتح المؤقت فقط."))
        if open:
            _test_open(self, dev, door, steps)
        return steps


# ====================================================================== مشترك
_MODE_DONE = {"open": "تم فتح الباب.", "close": "تم قفل الباب.", "always_open": "الباب الآن مفتوح دائماً.",
              "always_closed": "الباب الآن مقفل دائماً.", "normal": "عاد الباب للوضع العادي."}


def _status_from_error(ex):
    code = _http_status(ex)
    if code == 401:
        return _st(True, "unknown", MSG_AUTH)
    if code in (403, 404, 405, 501):
        return _st(True, "unknown", "متصل، لكن هذا الجهاز لا يدعم قراءة حالة الباب من البرنامج.")
    if isinstance(ex, DoorError):
        return _st(False, "offline", str(ex))
    if _is_net_error(ex) or code is None:
        return _st(False, "offline", MSG_OFFLINE)
    return _st(True, "unknown", friendly(ex))


def _test_open(drv, dev, door, steps):
    try:
        res = drv.open_door(dev, door)
        steps.append(("تجربة فتح الباب", bool(res.get("ok")), res.get("msg") or ""))
    except Exception as ex:
        steps.append(("تجربة فتح الباب", False, friendly(ex)))


def _test_tail(drv, dev, door, open, steps):
    st = drv.status(dev, door)
    if not st["online"]:
        steps.append(("قراءة حالة الباب", False, st["detail"]))
        return steps
    known = st["state"] != "unknown"
    steps.append(("قراءة حالة الباب", known, ("حالة الباب: %s." % STATES[st["state"]]) if known else st["detail"]))
    if open:
        _test_open(drv, dev, door, steps)
    return steps


def driver(dev, factory=None):
    b = brand_of(dev)
    return HikDriver(factory) if b == "hikvision" else DahuaDriver(factory) if b == "dahua" else ZkDriver(factory)


# ---------------------------------------------------------------------- سجل التدقيق
AUDIT_TAG = "تحكم بالباب"


def dev_label(dev):
    return str((dev or {}).get("name") or (dev or {}).get("ip") or "")


def _audit(repo, user, dev, door, action, res):
    if repo is None:
        return
    ok = bool((res or {}).get("ok"))
    what = "%s · %s · %s (%s) · الباب %s · %s" % (
        AUDIT_TAG, ACTIONS.get(action, action), dev_label(dev), (dev or {}).get("ip") or "", door,
        "تم" if ok else "فشل: %s" % ((res or {}).get("msg") or ""))
    try:
        repo.audit(user or "", what)
    except Exception:
        pass


def _guard(fn):
    try:
        return fn()
    except Exception as ex:
        return _fail(friendly(ex))


# ---------------------------------------------------------------------- الواجهة العامة
def open_door(dev, door=1, seconds=None, repo=None, user="", factory=None):
    """فتح مؤقت للباب. يرجع {"ok", "msg"} ولا يرمي استثناء أبداً."""
    res = _guard(lambda: driver(dev, factory).open_door(dev, door, seconds))
    _audit(repo, user, dev, door, "open", res)
    return res


def set_mode(dev, mode, door=1, repo=None, user="", factory=None):
    """mode من MODES. يرجع {"ok", "msg"} ولا يرمي استثناء أبداً."""
    if mode not in MODES:
        res = _fail(MSG_BAD_MODE)
    else:
        res = _guard(lambda: driver(dev, factory).set_mode(dev, mode, door))
    _audit(repo, user, dev, door, mode, res)
    return res


def status(dev, door=1, factory=None):
    try:
        return driver(dev, factory).status(dev, door)
    except Exception as ex:
        return _status_from_error(ex)


def test(dev, door=1, open=False, repo=None, user="", factory=None):
    """فحص الاتصال خطوة بخطوة. لا يفتح الباب إلا مع open=True (ويُسجَّل الفتح حينها بسجل التدقيق)."""
    try:
        steps = driver(dev, factory).test(dev, door, open)
    except Exception as ex:
        steps = [("تسجيل الدخول للجهاز", False, friendly(ex))]
    if open:
        last = [s for s in steps if s[0] == "تجربة فتح الباب"]
        if last:
            _audit(repo, user, dev, door, "open", {"ok": last[0][1], "msg": last[0][2]})
    return steps


def can_control(who):
    """هل يملك المستخدم صلاحية التحكم بالأبواب؟ who: صفحة (لها can)، أو صف مستخدم (role/perms/perms_x)، أو مجموعة مفاتيح."""
    from . import perms
    if who is None:
        return False
    f = getattr(who, "can", None)
    if callable(f):
        try:
            return bool(f(PERM))
        except Exception:
            return False
    if isinstance(who, dict):
        if str(who.get("role") or "") == "admin":
            return True
        raw = ",".join(str(who.get(k) or "") for k in ("perms", "perms_x"))
        granted = {x.strip() for x in raw.split(",") if x.strip()}
    elif isinstance(who, str):
        granted = {x.strip() for x in who.split(",") if x.strip()}
    else:
        granted = set(who)
    return perms.can(granted, PERM)


# ---------------------------------------------------------------------- الأجهزة والأحداث
def flagged_ids(repo):
    try:
        raw = str(repo.setting(DOOR_FLAG_KEY, "") or "")
    except Exception:
        return set()
    return {int(x) for x in raw.split(",") if x.strip().isdigit()}


def flag_door(repo, did, on=True):
    """يضيف/يشيل جهاز حضور من قائمة أجهزة التحكم بالأبواب (جهاز يسجّل حضوراً ويفتح باباً أيضاً)."""
    ids = flagged_ids(repo)
    (ids.add if on else ids.discard)(int(did))
    repo.set_setting(DOOR_FLAG_KEY, ",".join(str(x) for x in sorted(ids)))


def door_count(repo, dev):
    try:
        n = int(str(repo.setting(DOOR_COUNT_KEY % dev.get("id"), "1") or "1"))
    except (TypeError, ValueError):
        n = 1
    return max(1, min(n, 8))


def door_devices(repo):
    """أجهزة الأبواب: المضبوطة «فتح أبواب فقط»، أو Dahua، أو المؤشَّرة كأجهزة تحكم بباب."""
    try:
        devs = repo.devices()
    except Exception:
        return []
    ids = flagged_ids(repo)
    return [d for d in devs if (d.get("punch_mode") or "attendance") == "door" or brand_of(d) == "dahua"
            or bool(_int(d.get("door_ctl")) or 0) or _int(d.get("id")) in ids]


_RX_PUNCH = re.compile(r"رقم\s+(\S+)\s+الساعة\s+(\d{4}-\d{2}-\d{2}[ T]\d{2}:\d{2}(?::\d{2})?)")
_RX_METHOD = {re.compile(p): k for p, k in ((r"وجه|face", "face"), (r"بصمة|finger", "finger"), (r"كف|palm", "palm"),
                                              (r"كرت|بطاقة|card", "card"), (r"رمز سري|كلمة مرور|pin|password", "pin"), (r"qr", "qr"))}


def _method(text):
    t = (text or "").lower()
    for rx, k in _RX_METHOD.items():
        if rx.search(t):
            return k
    return ""


def today_events(repo, limit=50, day=None):
    """أحدث حركات الأبواب اليوم (الأحدث أولاً). كل عنصر:
    {"ts", "kind": "punch"|"remote", "ok", "code", "name", "device", "method", "method_ar", "action", "user", "msg"}.
    حركات الأجهزة تأتي من سجل التدقيق (بصمات أجهزة «فتح أبواب فقط» لا تُحفظ حضوراً)؛ طريقة التحقق لا يرسلها
    كل جهاز فتبقى فارغة حين لا تكون معروفة."""
    day = day or datetime.now().strftime("%Y-%m-%d")
    try:
        log = repo.audit_list(3000)
    except Exception:
        return []
    try:
        gates = {"جهاز: %s" % dev_label(d): dev_label(d) for d in door_devices(repo)}
    except Exception:
        gates = {}
    out, codes = [], set()
    for row in log:
        usr, what = str(row.get("usr") or ""), str(row.get("what") or "")
        ts = str(row.get("ts") or "")[:19]
        if what.startswith(AUDIT_TAG + " ·"):
            if not ts.startswith(day):
                continue
            parts = [p.strip() for p in what.split(" · ")]
            act = parts[1] if len(parts) > 1 else ""
            devn = re.sub(r"\s*\([^)]*\)\s*$", "", parts[2]) if len(parts) > 2 else ""
            res = parts[4] if len(parts) > 4 else ""
            ok = res.startswith("تم")
            out.append({"ts": ts, "kind": "remote", "ok": ok, "code": "", "name": usr or "النظام", "device": devn,
                        "method": "remote", "method_ar": METHODS["remote"], "action": act, "user": usr,
                        "msg": "" if ok else res.replace("فشل:", "", 1).strip()})
        elif usr in gates and what.startswith("فتح باب"):
            m = _RX_PUNCH.search(what)
            code, pts = (m.group(1), m.group(2)) if m else ("", ts)
            pts = pts.replace("T", " ")[:19]
            if not pts.startswith(day):
                continue
            meth = _method(what.split("الساعة", 1)[-1])
            codes.add(code)
            out.append({"ts": pts, "kind": "punch", "ok": True, "code": code, "name": "", "device": gates[usr],
                        "method": meth, "method_ar": METHODS.get(meth, ""), "action": "دخول", "user": "", "msg": ""})
    if codes:
        try:
            names = {str(e.get("code")): e.get("name") or e.get("name_ar") or "" for e in repo.employees(False)}
        except Exception:
            names = {}
        for e in out:
            if e["kind"] == "punch":
                e["name"] = names.get(e["code"]) or ("الموظف رقم %s" % e["code"] if e["code"] else "غير معروف")
    out.sort(key=lambda e: e["ts"], reverse=True)
    return out[:max(0, int(limit))] if limit else out


def summary(statuses, events):
    """أرقام شريط المؤشرات. statuses: قائمة نتائج status()."""
    return {"online": sum(1 for s in statuses if s.get("online")),
            "open": sum(1 for s in statuses if s.get("state") in ("open", "held")),
            "entries": sum(1 for e in events if e["kind"] == "punch" or (e["kind"] == "remote" and e["ok"] and e["action"] == ACTIONS["open"])),
            "denied": sum(1 for e in events if not e["ok"]),
            "offline": sum(1 for s in statuses if not s.get("online"))}
