# -*- coding: utf-8 -*-
"""100.13.0 — طبقات حماية البرنامج من التعديل والاختراق (تُترجم هي نفسها لكود آلة مع باقي البرنامج):

1) فحص سلامة الملفات: البناء يكتب integrity.json فيه بصمة SHA-256 لكل ملف مترجم + توقيع Ed25519 بمفتاح التحديثات.
   البرنامج المثبّت يتحقق من التوقيع ومن بصمة كل ملف عند الفتح؛ أي ملف معدّل أو ناقص أو مضاف = لا يفتح.
2) منع التصحيح (Debugger): البرنامج المثبّت يرفض العمل تحت أدوات تتبّع/تصحيح الكود.
3) تحديثات موقّعة: ملف التحديث latest.json يجب أن يحمل توقيعاً صحيحاً بمفتاح التحديثات، وإلا يُرفض التحديث.
4) إلغاء التراخيص عن بعد: قائمة أكواد ملغاة يوقّعها المالك من «مدير التراخيص» بمفتاحه الخاص وتُنشر بمستودع
   التحديثات؛ البرنامج يجلبها بالخلفية متى توفّر الإنترنت، وأي ترخيص رقمه التسلسلي فيها يتوقف ويطلب كوداً جديداً.
النسخة غير المثبّتة (تشغيل من الكود للتطوير والاختبارات) لا تُطبَّق عليها 1 و2."""
import base64
import hashlib
import json
import os
import sys

UPDATE_PUB = "B2TZNG5MJAYk6yPfHs4JY/DLNXQ+f+dR1AQyTlNM9Lc="       # المفتاح العام للتحديثات وسلامة الملفات
RELEASES_REPO = "osamazidanee-lab/AUREX-HR-PRO-Releases"            # مستودع عام للتحديثات فقط (لا كود)
RAW = "https://raw.githubusercontent.com/%s/main/%s"
MANIFEST = "integrity.json"
PROTECTED_DIRS = ("zkdesk", "zkapp")
BIN_EXT = (".pyd", ".so")


def frozen():
    return bool(getattr(sys, "frozen", False))


def _pub(b64=None):
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    return Ed25519PublicKey.from_public_bytes(base64.b64decode(b64 or UPDATE_PUB))


def _verify(data_bytes, sig_b64, pub=None):
    from cryptography.exceptions import InvalidSignature
    try:
        (pub or _pub()).verify(base64.b64decode(sig_b64 or ""), data_bytes)
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def canon(obj):
    return json.dumps(obj, ensure_ascii=False, sort_keys=True, separators=(",", ":")).encode("utf-8")


# ------------------------------------------------------------------ 1) سلامة الملفات
def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def scan(base):
    """للبناء: كل الوحدات المترجمة تحت مجلدات البرنامج المحمية: {اسم الوحدة: sha256}."""
    out = {}
    for pkg in PROTECTED_DIRS:
        for d, dirs, files in os.walk(os.path.join(base, pkg)):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for f in files:
                if f.endswith(BIN_EXT):
                    rel = os.path.relpath(os.path.join(d, f.split(".")[0]), base)
                    out[rel.replace(os.sep, ".")] = sha256_file(os.path.join(d, f))
    return out


def make_manifest(base, sign):
    """للبناء فقط: sign(bytes) -> توقيع base64."""
    mods = scan(base)
    return {"mods": mods, "sig": sign(canon(mods))}


def _origin(name):
    import importlib.util
    try:
        spec = importlib.util.find_spec(name)
    except (ImportError, ValueError, AttributeError):
        return None
    return getattr(spec, "origin", None) if spec else None


def check_integrity(manifest=None, pub=None, origin=_origin):
    """(سليم؟، سبب). يُستدعى عند فتح البرنامج المثبّت: كل وحدة بالبرنامج يجب أن تكون نفس الملف المترجم الموقّع
    بالبناء بالضبط — وحدة معدّلة أو مستبدلة بكود Python أو ناقصة = البرنامج لا يفتح."""
    if manifest is None:
        base = getattr(sys, "_MEIPASS", None) or os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        try:
            manifest = json.load(open(os.path.join(base, MANIFEST), encoding="utf-8"))
        except (OSError, ValueError):
            return False, "ملف سلامة البرنامج مفقود"
    mods = manifest.get("mods") or {}
    if len(mods) < 10 or not _verify(canon(mods), manifest.get("sig"), pub):
        return False, "توقيع سلامة البرنامج غير صحيح"
    for name, h in mods.items():
        path = origin(name)
        if not path or not path.endswith(BIN_EXT) or not os.path.isfile(path):
            return False, "وحدة ناقصة أو مستبدلة: %s" % name
        if sha256_file(path) != h:
            return False, "وحدة معدّلة: %s" % name
    return True, "ok"


# ------------------------------------------------------------------ 2) منع التصحيح
def debugger_attached():
    if sys.gettrace() is not None:
        return True
    if os.name == "nt":
        try:
            import ctypes
            k32 = ctypes.windll.kernel32
            if k32.IsDebuggerPresent():
                return True
            flag = ctypes.c_int(0)
            k32.CheckRemoteDebuggerPresent(k32.GetCurrentProcess(), ctypes.byref(flag))
            return bool(flag.value)
        except Exception:
            return False
    return False


def startup_guard():
    """(يسمح بالفتح؟، سبب). النسخة غير المثبّتة (تطوير/اختبارات) مسموحة دائماً."""
    if not frozen():
        return True, "dev"
    if debugger_attached():
        return False, "تم اكتشاف أداة تتبّع/تصحيح تعمل على البرنامج"
    return check_integrity()


# ------------------------------------------------------------------ 3) تحديثات موقّعة
def manifest_payload(m):
    return ("AUREXUPD1|%s|%s|%s" % (m.get("version", ""), m.get("url", ""), (m.get("sha256") or "").lower())).encode("utf-8")


def verify_update(m, pub=None):
    return bool(m) and _verify(manifest_payload(m), m.get("sig"), pub)


# ------------------------------------------------------------------ 4) إلغاء التراخيص عن بعد
def revoked_payload(serials, ts):
    from zkapp.licformat import revoked_payload as rp
    return rp(serials, ts)


def parse_revoked(doc, owner_pub):
    """قائمة ملغاة موقّعة بمفتاح المالك (نفس مفتاح التراخيص) → set أرقام تسلسلية، أو None إن كانت غير صالحة."""
    try:
        serials = [str(s).upper() for s in doc.get("serials", [])]
        ts = str(doc.get("ts", ""))
    except AttributeError:
        return None
    if owner_pub is None or not _verify(revoked_payload(serials, ts), doc.get("sig"), owner_pub):
        return None
    return set(serials)


def fetch_revoked(timeout=6, opener=None):
    import urllib.request
    url = RAW % (RELEASES_REPO, "revoked.json")
    op = opener or urllib.request.urlopen
    with op(urllib.request.Request(url, headers={"User-Agent": "AUREX-HR-PRO"}), timeout=timeout) as r:
        return json.loads(r.read().decode("utf-8"))


def check_revoked(db, serial, owner_pub, doc=None):
    """يجلب القائمة (أو يستعمل آخر قائمة صالحة محفوظة) ويرجع True إن كان هذا الترخيص ملغى."""
    def get(k):
        r = db.one("SELECT v FROM meta WHERE k=?", (k,))
        return r["v"] if r else ""

    def put(k, v):
        if db.one("SELECT k FROM meta WHERE k=?", (k,)):
            db.x("UPDATE meta SET v=? WHERE k=?", (v, k))
        else:
            db.insert("meta", {"k": k, "v": v})
    if doc is None:
        try:
            doc = fetch_revoked()
        except Exception:
            doc = None
    serials = parse_revoked(doc, owner_pub) if doc else None
    if serials is not None:
        old = get("revoked_ts")
        if str(doc.get("ts", "")) >= old:                 # لا نقبل قائمة أقدم من المحفوظة (منع إرجاع قائمة قديمة)
            put("revoked_doc", json.dumps(doc)); put("revoked_ts", str(doc.get("ts", "")))
        else:
            serials = None                                # 100.15.2: قائمة أقدم موقّعة لا تُستعمل أبداً — نعتمد المحفوظة الأحدث
    if serials is None:
        try:
            serials = parse_revoked(json.loads(get("revoked_doc") or "{}"), owner_pub) or set()
        except ValueError:
            serials = set()
    return bool(serial) and serial.upper() in serials


# ------------------------------------------------------------------ 5) سجل محاولات الاختراق → تيليجرام فوراً
def _incident_file():
    d = os.environ.get("ZK_DESK_DIR") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4")
    os.makedirs(d, exist_ok=True)
    return os.path.join(d, "security_incidents.log")


def record_incident(text):
    """يسجّل محاولة اختراق/تلاعب (ملف معدّل، أداة تصحيح، كود مزوّر، محاولات دخول خاطئة) لتُرسل لتيليجرام المدير."""
    from datetime import datetime
    try:
        with open(_incident_file(), "a", encoding="utf-8") as f:
            f.write("%s | %s\n" % (datetime.now().strftime("%Y-%m-%d %H:%M:%S"), str(text).replace("\n", " ")[:300]))
    except OSError:
        pass


def take_incidents():
    """يقرأ المحاولات المسجلة ويفرّغ السجل (بعد إرسالها)."""
    p = _incident_file()
    try:
        lines = [x.strip() for x in open(p, encoding="utf-8") if x.strip()]
        os.remove(p)
        return lines
    except OSError:
        return []
