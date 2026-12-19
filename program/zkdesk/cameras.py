"""100.42.0 — كاميرات الأقسام (IP): بث مباشر داخل البرنامج بلا تسجيل ولا حفظ.

• الماركات: Hikvision، Dahua، Provision-ISR، و«عام RTSP/ONVIF». الماركة بتعبّي قالب رابط البث والمنفذ ومسار الصورة
  (snapshot)، وكلهم بيتعدّلوا من الشاشة (الموديلات بتختلف).
• كلمة سر الكاميرا مشفّرة بمفتاح القاعدة (نفس تشفير الحقول الحسّاسة: repo.f بحقل «cam_pass»)، وما بتطلع أبداً
  بسجل التدقيق ولا سجل التعديلات ولا التصدير؛ وبالنسخة الاحتياطية بتضل مشفّرة (بمفتاح من كلمة سر النسخة — backup.py).
• الصلاحيات هون (مش بالواجهة بس): الإدارة لمدير النظام بس، والمشاهدة لمدير النظام أو لمين معه «cameras.view»
  وبحدود أقسامه (نطاق الأقسام تبع المستخدم). الجوال وتيليجرام والويب ما إلهم أي وصول.
• هاد الملف بلا واجهة: الواجهة بـ gui/campage.py (الإدارة) وgui/camlive.py (البث والتصوير)."""
import re
import socket
import threading
import time
from datetime import datetime
from urllib.parse import quote

from . import perms

ENC_FIELD = "cam_pass"                    # اسم الحقل (AAD) لتشفير كلمة السر
SETTING_ON = "cameras_on"                 # المفتاح العام «الكاميرات مفعّلة»
MAX_VIEWS = 4                             # أقصى عدد نوافذ بث مفتوحة بنفس الوقت
QUALITIES = ("sub", "main")              # sub = خفيفة (الافتراضي)، main = عالية

# الماركة → الاسم، منفذ RTSP، منفذ HTTP، {شكل المسار: (قالب RTSP، {الجودة: رمز البث})}، الشكل الافتراضي، مسار الصورة،
# مسار معلومات الجهاز. القوالب: {ip} {port} {http} {ch} {ch2} (القناة برقمين) {s} (رمز البث حسب الجودة) {user} {pass}،
# و{s:عالية|خفيفة} جوّا القالب نفسه (رابطين مختلفين بنفس السطر — هيك بينحفظ اللي بيجيبه ONVIF). كلها بتتعدّل من الشاشة.
# 100.43.0: ماركات أكثر + «ONVIF (تلقائي)» اللي بيسأل الكاميرا نفسها عن روابطها (بيشتغل مع أغلب كاميرات IP).
BRANDS = {
    "hikvision": {"label": "Hikvision / HiLook / HiWatch", "rtsp_port": 554, "http_port": 80,
                  "paths": {"std": ("rtsp://{ip}:{port}/Streaming/Channels/{ch}{s}", {"sub": "02", "main": "01"})}, "path": "std",
                  "snap": "/ISAPI/Streaming/channels/{ch}01/picture", "info": "/ISAPI/System/deviceInfo"},
    "dahua": {"label": "Dahua / Imou / CP Plus / Lorex", "rtsp_port": 554, "http_port": 80,
              "paths": {"std": ("rtsp://{ip}:{port}/cam/realmonitor?channel={ch}&subtype={s}", {"sub": "1", "main": "0"})}, "path": "std",
              "snap": "/cgi-bin/snapshot.cgi?channel={ch}", "info": "/cgi-bin/magicBox.cgi?action=getDeviceType"},
    # Provision-ISR (برنامج TVT): الكاميرات الحالية /profile1 (عالية) و/profile2 (خفيفة)؛ أجهزة NVR والأقدم chID=القناة&streamType
    "provision": {"label": "Provision-ISR", "rtsp_port": 554, "http_port": 80,
                  "paths": {"profile": ("rtsp://{ip}:{port}/profile{s}", {"sub": "2", "main": "1"}),
                            "chid": ("rtsp://{ip}:{port}/chID={ch}&streamType={s}&linkType=tcp", {"sub": "sub", "main": "main"})}, "path": "profile",
                  "snap": "", "info": "/GetDeviceInfo"},
    "ezviz": {"label": "EZVIZ", "rtsp_port": 554, "http_port": 80,
              "paths": {"std": ("rtsp://{ip}:{port}/h264/ch{ch}/{s}/av_stream", {"sub": "sub", "main": "main"})}, "path": "std", "snap": "", "info": ""},
    "uniview": {"label": "Uniview (UNV) / Uniarch", "rtsp_port": 554, "http_port": 80,
                "paths": {"std": ("rtsp://{ip}:{port}/unicast/c{ch}/s{s}/live", {"sub": "1", "main": "0"})}, "path": "std", "snap": "", "info": ""},
    "axis": {"label": "Axis", "rtsp_port": 554, "http_port": 80,
             "paths": {"std": ("rtsp://{ip}:{port}/axis-media/media.amp?camera={ch}{s}", {"sub": "&resolution=640x360", "main": ""})}, "path": "std",
             "snap": "/axis-cgi/jpg/image.cgi?camera={ch}", "info": ""},
    "hanwha": {"label": "Hanwha Wisenet / Samsung", "rtsp_port": 554, "http_port": 80,
               "paths": {"std": ("rtsp://{ip}:{port}/profile{s}/media.smp", {"sub": "3", "main": "2"})}, "path": "std",
               "snap": "/stw-cgi/video.cgi?msubmenu=snapshot&action=view", "info": ""},
    "reolink": {"label": "Reolink", "rtsp_port": 554, "http_port": 80,
                "paths": {"std": ("rtsp://{ip}:{port}/h264Preview_{ch2}_{s}", {"sub": "sub", "main": "main"})}, "path": "std", "snap": "", "info": ""},
    "tplink": {"label": "TP-Link Tapo / VIGI", "rtsp_port": 554, "http_port": 2020,
               "paths": {"std": ("rtsp://{ip}:{port}/stream{s}", {"sub": "2", "main": "1"})}, "path": "std", "snap": "", "info": ""},
    "milesight": {"label": "Milesight", "rtsp_port": 554, "http_port": 80,
                  "paths": {"std": ("rtsp://{ip}:{port}/{s}", {"sub": "sub", "main": "main"})}, "path": "std", "snap": "", "info": ""},
    "vivotek": {"label": "Vivotek", "rtsp_port": 554, "http_port": 80,
                "paths": {"std": ("rtsp://{ip}:{port}/live{ch}s{s}.sdp", {"sub": "2", "main": "1"})}, "path": "std",
                "snap": "/cgi-bin/viewer/video.jpg", "info": ""},
    "bosch": {"label": "Bosch", "rtsp_port": 554, "http_port": 80,
              "paths": {"std": ("rtsp://{ip}:{port}/?inst={s}", {"sub": "2", "main": "1"})}, "path": "std", "snap": "/snap.jpg", "info": ""},
    "foscam": {"label": "Foscam", "rtsp_port": 88, "http_port": 88,
               "paths": {"std": ("rtsp://{ip}:{port}/video{s}", {"sub": "Sub", "main": "Main"})}, "path": "std", "snap": "", "info": ""},
    "xmeye": {"label": "XMeye / NetSurveillance (DVR صيني)", "rtsp_port": 554, "http_port": 80,
              "paths": {"std": ("rtsp://{ip}:{port}/user={user}&password={pass}&channel={ch}&stream={s}.sdp?real_stream", {"sub": "1", "main": "0"})},
              "path": "std", "snap": "", "info": ""},
    "onvif": {"label": "ONVIF (تلقائي: أي كاميرا)", "rtsp_port": 554, "http_port": 80,
              "paths": {"auto": ("", {"sub": "", "main": ""})}, "path": "auto", "snap": "", "info": ""},
    "generic": {"label": "Generic RTSP/ONVIF", "rtsp_port": 554, "http_port": 80,
                "paths": {"custom": ("", {"sub": "", "main": ""})}, "path": "custom", "snap": "", "info": ""},
}
PATH_LABELS = {"std": "المسار القياسي", "chid": "chID=القناة&streamType (أجهزة NVR والأقدم)", "profile": "‏/profile2 (خفيفة) و‎/profile1 (عالية)، الكاميرات الحالية",
               "custom": "رابط تكتبه يدوياً", "auto": "من الكاميرا نفسها (ONVIF) وقت «فحص الاتصال»"}
BRAND_LABELS = {k: v["label"] for k, v in BRANDS.items()}


class CameraDenied(PermissionError):
    """رفض من طبقة البيانات (مش الواجهة) — لمين ما عنده صلاحية."""


# ------------------------------------------------------------------ الصلاحيات
def is_admin(user):
    return bool(user) and perms.is_admin_user(user)


def can_view(user):
    """مدير النظام دايماً، وغيره بس إذا انعطى «cameras.view» صراحةً."""
    if not user:
        return False
    g = perms.parse(user)
    return "*" in g or "cameras.view" in g


def _scope(user):
    return None if is_admin(user) else perms.scope(user)


def in_scope(user, cam):
    """الكاميرا ضمن أقسام المستخدم؟ (بلا نطاق = كل الأقسام؛ الكاميرا بلا قسم بس لمين ما إله نطاق)."""
    sc = _scope(user)
    if sc is None:
        return True
    try:
        return int(cam.get("dept_id") or 0) in sc
    except (TypeError, ValueError):
        return False


def _need_admin(user):
    if not is_admin(user):
        raise CameraDenied("إدارة الكاميرات لمدير النظام فقط")


def _need_view(repo, user, cam=None):
    if not can_view(user):
        raise CameraDenied("ليس لديك صلاحية مشاهدة الكاميرات")
    if not enabled(repo) and not is_admin(user):
        raise CameraDenied("الكاميرات غير مفعّلة من الإعدادات")
    if cam is not None and not in_scope(user, cam):
        raise CameraDenied("هذه الكاميرا خارج أقسامك")


# ------------------------------------------------------------------ الإعداد العام
def enabled(repo):
    try:
        return str(repo.setting(SETTING_ON, "1") or "1") != "0"
    except Exception:
        return False


def set_enabled(repo, user, on):
    _need_admin(user)
    repo.set_setting(SETTING_ON, "1" if on else "0")
    repo.audit((user or {}).get("username", ""), "الكاميرات %s (المفتاح العام)" % ("مفعّلة" if on else "مطفية"))


# ------------------------------------------------------------------ الروابط
def brand(key):
    return BRANDS.get(str(key or "").lower(), BRANDS["generic"])


def norm_brand(key):
    k = str(key or "").strip().lower()
    return k if k in BRANDS else "generic"


def default_tpl(brand_key, path=None):
    b = brand(brand_key)
    return b["paths"].get(path or b["path"], b["paths"][b["path"]])[0]


def stream_token(brand_key, path, quality):
    b = brand(brand_key)
    return b["paths"].get(path or b["path"], b["paths"][b["path"]])[1].get(quality if quality in QUALITIES else "sub", "")


def host(ip):
    """العنوان جاهز للرابط: IPv6 بين قوسين."""
    ip = str(ip or "").strip()
    return "[%s]" % ip if ip.count(":") > 1 and not ip.startswith("[") else ip


_QS = re.compile(r"\{s:([^|{}]*)\|([^{}]*)\}")


def _fill(tpl, cam, quality, password=None):
    """يعبّي القالب. password=None → {pass} بتطلع *** (للعرض والسجلات)."""
    q = quality if quality in QUALITIES else "sub"
    ch = max(1, int(cam.get("channel") or 1))
    vals = {"ip": host(cam.get("ip")), "port": int(cam.get("rtsp_port") or brand(cam.get("brand"))["rtsp_port"]),
            "ch": ch, "ch2": "%02d" % ch, "s": stream_token(cam.get("brand"), cam.get("path"), q),
            "http": int(cam.get("http_port") or 80), "user": quote(str(cam.get("username") or ""), safe=""),
            "pass": "***" if password is None else quote(str(password), safe="")}
    out = _QS.sub(lambda m: m.group(1) if q == "main" else m.group(2), str(tpl or ""))
    for k, v in vals.items():
        out = out.replace("{%s}" % k, str(v))
    return out


def rtsp_url(cam, quality=None, password=None):
    """رابط البث حسب الماركة والقناة والجودة. password=None → بلا اسم مستخدم/كلمة سر (للعرض والسجلات)."""
    q = quality or cam.get("quality") or "sub"
    tpl = str(cam.get("rtsp_tpl") or "").strip() or default_tpl(cam.get("brand"), cam.get("path"))
    url = _fill(tpl, cam, q, password)
    if not url:
        return ""
    if not re.match(r"^[a-zA-Z][a-zA-Z0-9+.-]*://", url):
        url = "rtsp://" + url.lstrip("/")
    user = str(cam.get("username") or "")
    if password is not None and user and "@" not in url.split("://", 1)[1].split("/", 1)[0]:
        sch, rest = url.split("://", 1)
        url = "%s://%s:%s@%s" % (sch, quote(user, safe=""), quote(str(password), safe=""), rest)
    return url


def snapshot_url(cam):
    """رابط صورة واحدة عبر HTTP (للفحص وللبديل لو البث ما اشتغل)، أو "" إذا ما في مسار."""
    path = str(cam.get("snap_path") if cam.get("snap_path") is not None else brand(cam.get("brand"))["snap"]).strip()
    if not path or not str(cam.get("ip") or "").strip():
        return ""
    path = _fill(path, cam, cam.get("quality") or "sub")
    if re.match(r"^https?://", path):
        return path
    port = int(cam.get("http_port") or 80)
    h = host(cam.get("ip")) + ("" if port == 80 else ":%d" % port)
    return "http://%s/%s" % (h, path.lstrip("/"))


def redact(url):
    """يشيل اسم المستخدم وكلمة السر من أي رابط (للسجلات والأخطاء)."""
    out = re.sub(r"(://)[^/@\s]*@", r"\1***@", str(url or ""))
    return re.sub(r"(?i)((?:password|pass|pwd)=)[^&\s]*", r"\1***", out)


# ------------------------------------------------------------------ القاعدة
COLS = ("id", "name", "dept_id", "brand", "path", "ip", "rtsp_port", "http_port", "username", "channel", "quality", "enabled",
        "rtsp_tpl", "snap_path", "model", "created")


def _public(r):
    """صف بلا أي سر (كلمة السر ما بتطلع من هون أبداً)."""
    d = {k: r.get(k) for k in COLS}
    d["enabled"] = int(d.get("enabled") or 0)
    d["dept_id"] = int(d["dept_id"]) if d.get("dept_id") not in (None, "") else None
    d["has_pass"] = bool(r.get("pass_enc"))
    return d


def _rows(repo):
    return repo.db.q("SELECT * FROM cameras ORDER BY name")


def list_all(repo, user):
    """كل الكاميرات (لشاشة الإدارة) — مدير النظام بس."""
    _need_admin(user)
    return [_public(r) for r in _rows(repo)]


def visible(repo, user, dept_id=None):
    """الكاميرات المفعّلة اللي بيقدر هالمستخدم يشوفها (ضمن أقسامه)؛ قائمة فاضية لمين ما إله صلاحية."""
    if not can_view(user) or not enabled(repo):
        return []
    out = []
    for r in _rows(repo):
        c = _public(r)
        if not c["enabled"] or not in_scope(user, c):
            continue
        if dept_id is not None and (c["dept_id"] or 0) != int(dept_id or 0):
            continue
        out.append(c)
    return out


def get(repo, user, cid):
    r = repo.db.one("SELECT * FROM cameras WHERE id=?", (int(cid),))
    if not r:
        return None
    c = _public(r)
    if not is_admin(user):
        _need_view(repo, user, c)
        if not c["enabled"]:
            raise CameraDenied("هذه الكاميرا غير مفعّلة")
    return c


def secret(repo, user, cid):
    """كلمة سر الكاميرا (مفكوكة) — بس لمين بيحق له يشوفها، وبالذاكرة بس (للبث نفسه)."""
    c = get(repo, user, cid)
    if c is None:
        raise CameraDenied("الكاميرا غير موجودة")
    r = repo.db.one("SELECT pass_enc FROM cameras WHERE id=?", (int(cid),))
    try:
        return repo.f.dec(ENC_FIELD, (r or {}).get("pass_enc") or "")
    except Exception:
        return ""


def _clean(data, testing=False):
    """testing=True: للفحص — كاميرا ONVIF بلا رابط مسموحة (الفحص هو اللي بيجيب الرابط)."""
    d = dict(data or {})
    name = str(d.get("name") or "").strip()[:120]
    ip = str(d.get("ip") or "").strip()[:60]
    if not name or not ip:
        raise ValueError("اسم الكاميرا وعنوانها (IP) مطلوبين")
    if not re.match(r"^[A-Za-z0-9.\-:\[\]_]+$", ip):
        raise ValueError("عنوان IP غير صحيح")
    if ip.count(":") == 1:                                       # 192.168.1.5:8000 — المنفذ إله خانة لحاله
        raise ValueError("اكتب العنوان دون المنفذ، فللمنفذ خانة مستقلة")
    b = norm_brand(d.get("brand")); bb = BRANDS[b]
    path = str(d.get("path") or bb["path"])
    if path not in bb["paths"]:
        path = bb["path"]

    def port(k, dflt):
        try:
            v = int(d.get(k) or dflt)
        except (TypeError, ValueError):
            raise ValueError("رقم المنفذ غير صحيح")
        if not 1 <= v <= 65535:
            raise ValueError("رقم المنفذ غير صحيح")
        return v
    try:
        ch = int(d.get("channel") or 1)
    except (TypeError, ValueError):
        ch = 1
    q = d.get("quality") if d.get("quality") in QUALITIES else "sub"
    tpl = str(d.get("rtsp_tpl") or "").strip()[:500]
    if b == "generic" and not tpl:
        raise ValueError("يجب كتابة رابط البث (RTSP) للكاميرا العامة")
    if b == "onvif" and not tpl and not testing:
        raise ValueError("كاميرا ONVIF: اضغط «فحص الاتصال» أولاً لجلب رابط البث من الكاميرا")
    snap = d.get("snap_path")
    snap = bb["snap"] if snap is None else str(snap).strip()[:300]
    dept = d.get("dept_id")
    try:
        dept = int(dept) if dept not in (None, "", 0, "0") else None
    except (TypeError, ValueError):
        dept = None
    return {"name": name, "ip": ip, "brand": b, "path": path, "rtsp_port": port("rtsp_port", bb["rtsp_port"]),
            "http_port": port("http_port", bb["http_port"]), "username": str(d.get("username") or "").strip()[:120],
            "channel": max(1, min(512, ch)), "quality": q, "enabled": 1 if d.get("enabled", 1) else 0, "rtsp_tpl": tpl,
            "snap_path": snap, "dept_id": dept}


def save(repo, user, data, password=None):
    """إضافة/تعديل كاميرا (مدير النظام بس). password=None = كلمة السر القديمة بتضل. يرجع رقم الكاميرا."""
    _need_admin(user)
    d = _clean(data); cid = data.get("id")
    if password is not None:
        d["pass_enc"] = repo.f.enc(ENC_FIELD, password) if password else ""
    who = (user or {}).get("username", "")
    if cid:
        old = repo.db.one("SELECT id FROM cameras WHERE id=?", (int(cid),))
        if not old:
            raise ValueError("الكاميرا غير موجودة")
        keys = list(d)
        repo.db.x("UPDATE cameras SET %s WHERE id=?" % ",".join("%s=?" % k for k in keys), tuple(d[k] for k in keys) + (int(cid),))
        repo.audit(who, "تعديل كاميرا: %s · %s%s" % (d["name"], d["ip"], " · تغيير كلمة المرور" if password is not None else ""))
        return int(cid)
    d["created"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S"); d.setdefault("pass_enc", ""); d["model"] = ""
    cid = repo.db.insert("cameras", d)
    repo.audit(who, "إضافة كاميرا: %s · %s" % (d["name"], d["ip"]))
    return cid


def set_cam_enabled(repo, user, cid, on):
    _need_admin(user)
    r = repo.db.one("SELECT name FROM cameras WHERE id=?", (int(cid),))
    if not r:
        return
    repo.db.x("UPDATE cameras SET enabled=? WHERE id=?", (1 if on else 0, int(cid)))
    repo.audit((user or {}).get("username", ""), "كاميرا %s: %s" % ("تشغيل" if on else "إيقاف", r["name"]))


def delete(repo, user, cid):
    _need_admin(user)
    r = repo.db.one("SELECT name FROM cameras WHERE id=?", (int(cid),))
    repo.db.x("DELETE FROM cameras WHERE id=?", (int(cid),))
    if r:
        repo.audit((user or {}).get("username", ""), "حذف كاميرا: %s" % r["name"])


def set_model(repo, user, cid, model):
    _need_admin(user)
    repo.db.x("UPDATE cameras SET model=? WHERE id=?", (str(model or "")[:120], int(cid)))


# ------------------------------------------------------------------ سجل التدقيق (بلا صور ولا أسرار)
def log_open(repo, user, cam, dept_name=""):
    repo.audit((user or {}).get("username", ""), "فتح بث كاميرا: %s%s" % (cam.get("name", ""), (" · " + str(dept_name)) if dept_name else ""))


def log_shot(repo, user, cam, filename):
    import os
    repo.audit((user or {}).get("username", ""), "تصوير من كاميرا: %s · الملف %s" % (cam.get("name", ""), os.path.basename(str(filename))))


# ------------------------------------------------------------------ الحالة (بالخلفية، خفيفة: فتح منفذ بس)
_PROBE = {}
_PROBE_LOCK = threading.Lock()
PROBE_TTL = 55.0


def port_open(host, port, timeout=0.8):
    try:
        with socket.create_connection((str(host), int(port)), timeout=timeout):
            return True
    except (OSError, ValueError):
        return False


def probe(cams, timeout=0.8, force=False):
    """{رقم الكاميرا: متصلة؟} — فتح منفذ RTSP بس (بلا فيديو ولا تحميل)، بالتوازي، ومحفوظ دقيقة."""
    now = time.monotonic(); out = {}; todo = []
    with _PROBE_LOCK:
        for c in cams:
            hit = _PROBE.get(c["id"])
            if hit and not force and now - hit[0] < PROBE_TTL:
                out[c["id"]] = hit[1]
            else:
                todo.append(c)

    def one(c):
        ok = port_open(c.get("ip"), c.get("rtsp_port") or 554, timeout)
        with _PROBE_LOCK:
            _PROBE[c["id"]] = (time.monotonic(), ok)
        out[c["id"]] = ok
    for i in range(0, len(todo), 64):                         # كل الكاميرات، 64 مع بعض بالدفعة
        ths = [threading.Thread(target=one, args=(c,), daemon=True) for c in todo[i:i + 64]]
        for t in ths:
            t.start()
        for t in ths:
            t.join(timeout + 0.5)
    return out


def dept_summary(repo, user, check=True):
    """{رقم القسم: {"n": عدد الكاميرات، "on": في وحدة متصلة؟}} للمداومين الآن — فاضي لمين ما إله صلاحية."""
    cams = visible(repo, user)
    if not cams:
        return {}
    st = probe(cams) if check else {}
    out = {}
    for c in cams:
        if c["dept_id"] is None:
            continue
        s = out.setdefault(c["dept_id"], {"n": 0, "on": False, "ids": []})
        s["n"] += 1; s["ids"].append(c["id"]); s["on"] = s["on"] or bool(st.get(c["id"]))
    return out


# ------------------------------------------------------------------ HTTP (صورة واحدة + الموديل) — digest أولاً
MAX_BODY = 8 * 1024 * 1024


def http_get(url, user, password, timeout=4.0, limit=MAX_BODY):
    """GET بمصادقة Digest (والرجوع لـ Basic إذا الكاميرا طلبتها). يرجع (الكود، المحتوى، نوع المحتوى).
    100.43.0: بيقرا بالتدريج — أقصى شي limit بايت وtimeout×2 ثانية بالكامل (مسار صورة غلط بيدل على بث فيديو ما بيعلّق)."""
    import requests
    from requests.auth import HTTPBasicAuth, HTTPDigestAuth
    s = requests.Session(); s.trust_env = False
    deadline = time.monotonic() + max(1.0, timeout * 2)

    def get(auth):
        r = s.get(url, auth=auth, timeout=(min(2.5, timeout), timeout), stream=True)
        buf = bytearray()
        try:
            for chunk in r.iter_content(65536):
                buf += chunk
                if len(buf) >= limit or time.monotonic() > deadline:
                    break
        finally:
            r.close()
        return r, bytes(buf[:limit])
    try:
        auth = HTTPDigestAuth(user or "", password or "") if (user or password) else None
        r, body = get(auth)
        if r.status_code == 401 and (user or password) and "basic" in str(r.headers.get("WWW-Authenticate", "")).lower():
            r, body = get(HTTPBasicAuth(user or "", password or ""))
        return r.status_code, body, str(r.headers.get("Content-Type", ""))
    finally:
        s.close()


def is_image(data):
    b = bytes(data[:12] or b"")
    return b.startswith(b"\xff\xd8") or b.startswith(b"\x89PNG") or (b[:4] == b"RIFF" and b[8:12] == b"WEBP")


AUTH_ERR = "اسم المستخدم أو كلمة المرور غير صحيحة (401)"
HIK_NVR_SNAP = "/ISAPI/ContentMgmt/StreamingProxy/channels/{ch}01/picture"


# 100.43.0: نتذكّر اسم المستخدم/كلمة السر اللي انرفضت لكل كاميرا (بالذاكرة، كبصمة SHA-256 بس) — ما منرجع نجرّبها
# لحتى تتغيّر أو تمرق AUTH_HOLD ثانية. هيك ما بتنقفل الكاميرا من كثرة فتح النافذة أو تغيير الجودة.
AUTH_HOLD = 15 * 60
_BAD_AUTH = {}
_BAD_LOCK = threading.Lock()


def _auth_key(cam, password):
    import hashlib
    raw = "%s|%s|%s" % (str(cam.get("ip") or "").strip().lower(), cam.get("username") or "", password or "")
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def mark_bad_auth(cam, password):
    with _BAD_LOCK:
        _BAD_AUTH[_auth_key(cam, password)] = time.monotonic()


def clear_bad_auth(cam, password):
    with _BAD_LOCK:
        _BAD_AUTH.pop(_auth_key(cam, password), None)


def auth_blocked(cam, password):
    """ثواني متبقية إذا هالاسم/كلمة السر انرفضوا قريباً (0 = مسموح نجرّب)."""
    with _BAD_LOCK:
        t = _BAD_AUTH.get(_auth_key(cam, password))
        if t is None:
            return 0
        left = AUTH_HOLD - (time.monotonic() - t)
        if left <= 0:
            _BAD_AUTH.pop(_auth_key(cam, password), None)
            return 0
        return int(left) + 1


AUTH_HELD = "رُفض اسم المستخدم أو كلمة المرور قبل قليل. صحّحهما (أو انتظر %d دقيقة) حتى لا تُقفل الكاميرا"


def auth_failed(msg):
    """رفض دخول؟ (ما منعيد المحاولة أبداً: Hikvision وDahua بيقفلوا العنوان بعد كم محاولة غلط)."""
    m = str(msg or "").lower()
    return "401" in m or "unauthorized" in m or "authoriz" in m or m == AUTH_ERR.lower()


def fetch_snapshot(cam, password, timeout=4.0):
    """صورة واحدة (بايتات JPEG/PNG بالذاكرة بس — ما بتنحفظ). يرجع (البايتات، الخطأ).
    401 = توقف فوراً بلا إعادة. Hikvision NVR: لو المسار القياسي ما عطى صورة بنجرّب StreamingProxy مرة."""
    url = snapshot_url(cam)
    if not url:
        return None, "لا يوجد مسار صورة (snapshot) لهذه الكاميرا"
    if auth_blocked(cam, password):
        return None, AUTH_ERR
    tries = [url]
    if norm_brand(cam.get("brand")) == "hikvision" and str(cam.get("snap_path") or BRANDS["hikvision"]["snap"]) == BRANDS["hikvision"]["snap"]:
        tries.append(snapshot_url(dict(cam, snap_path=HIK_NVR_SNAP)))
    code = 0
    for u in tries:
        try:
            code, body, _ct = http_get(u, cam.get("username"), password, timeout)
        except Exception as e:
            return None, redact(str(e))[:160]
        if code == 401:
            mark_bad_auth(cam, password)
            return None, AUTH_ERR
        if code == 403:
            return None, "الكاميرا رفضت الطلب (403)"
        if code == 200 and is_image(body):
            return body, ""
    return None, "الكاميرا ردّت بدون صورة (HTTP %s)" % code


def fetch_model(cam, password, timeout=3.0):
    """موديل الكاميرا إذا الماركة بتعطيه (Hikvision ISAPI deviceInfo، Dahua magicBox) — وإلا ""."""
    path = brand(cam.get("brand")).get("info") or ""
    if not path or not cam.get("ip"):
        return ""
    port = int(cam.get("http_port") or 80)
    url = "http://%s%s%s" % (host(cam["ip"]), "" if port == 80 else ":%d" % port, path)
    try:
        code, body, _ct = http_get(url, cam.get("username"), password, timeout)
    except Exception:
        return ""
    if code != 200:
        return ""
    txt = body.decode("utf-8", "replace")
    m = re.search(r"<(?:model|deviceModel|productModel)>\s*([^<]{1,80})\s*</", txt, re.I) or re.search(r"(?:^|\n)\s*type\s*=\s*([^\r\n]{1,80})", txt)
    return m.group(1).strip() if m else ""


def test(cam, password):
    """فحص الاتصال (بخيط خلفي): ONVIF (إذا الماركة «تلقائي» أو الرابط فاضي)، المنفذ، صورة واحدة إذا في مسار، والموديل.
    ما بينحفظ شي. out["onvif"] = الروابط اللي عطتها الكاميرا (الشاشة بتعبّيها بالنموذج)."""
    t0 = time.monotonic()
    cam = dict(cam)
    out = {"ok": False, "rtsp": False, "image": None, "model": "", "error": "", "onvif": None, "auth": False}
    left = auth_blocked(cam, password)
    if left:
        out["error"] = AUTH_HELD % max(1, (left + 59) // 60); out["auth"] = True
        out["ms"] = int((time.monotonic() - t0) * 1000)
        return out
    b = norm_brand(cam.get("brand"))
    if b == "onvif" or (b == "generic" and not str(cam.get("rtsp_tpl") or "").strip()):
        from . import camfind
        try:
            ov = camfind.onvif_setup(cam, password)
            out["onvif"] = ov; out["model"] = ov.get("model") or ""
            cam.update({k: ov[k] for k in ("rtsp_tpl", "rtsp_port", "snap_path", "http_port")})
        except camfind.OnvifAuth:
            out["error"] = AUTH_ERR; out["auth"] = True
            out["ms"] = int((time.monotonic() - t0) * 1000)
            return out
        except Exception as e:
            out["error"] = "ONVIF: " + redact(str(e))[:160]
    out["rtsp"] = port_open(cam.get("ip"), cam.get("rtsp_port") or 554, 2.0)
    if snapshot_url(cam):
        img, err = fetch_snapshot(cam, password)
        out["image"] = img
        if err:
            out["error"] = err
        out["auth"] = err == AUTH_ERR
        if img is not None and not out["model"]:
            out["model"] = fetch_model(cam, password)
    elif not out["rtsp"] and not out["error"]:
        out["error"] = "منفذ البث (RTSP) مغلق أو العنوان غير صحيح"
    out["ok"] = bool(out["image"] is not None or out["rtsp"]) and not out["auth"]
    out["ms"] = int((time.monotonic() - t0) * 1000)
    return out


# ------------------------------------------------------------------ التصوير (الشي الوحيد اللي بينحفظ)
_BAD = re.compile(r'[<>:"/\\|?*\x00-\x1f]+')


def shot_name(dept, camera, when=None):
    """AUREX_<القسم>_<الكاميرا>_<YYYY-MM-DD_HH-MM-SS>.png"""
    def part(s):
        s = _BAD.sub("-", str(s or "").strip()); s = re.sub(r"[\s-]+", "-", s).strip(".- ")
        return s[:40] or "-"
    return "AUREX_%s_%s_%s.png" % (part(dept), part(camera), (when or datetime.now()).strftime("%Y-%m-%d_%H-%M-%S"))
