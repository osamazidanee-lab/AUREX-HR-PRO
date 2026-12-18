"""التحديث التلقائي لـ AUREX HR PRO.
يفحص البرنامج ملف latest.json الذي ينشره بناء GitHub بجانب المثبّت في فرع builds-desktop، فيقارن رقم النسخة،
ويُنزّل المثبّت (بلا توكن)، ويتحقق من بصمته SHA-256 قبل تشغيله.
تنبيه: من يملك صلاحية الدفع إلى المستودع يملك نشر تحديث — فعّل التحقق بخطوتين على حساب GitHub.
"""
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.request

# 100.13.0: التحديثات من مستودع عام منفصل فيه المثبّت وملف التحديث فقط (كود البرنامج بمستودع خاص)،
# وملف التحديث يجب أن يكون موقّعاً بمفتاح التحديثات (protect.verify_update) وإلا يُرفض.
UPDATE_REPO = os.environ.get("ZK_UPDATE_REPO", "osamazidanee-lab/AUREX-HR-PRO-Releases")
MANIFEST_URL = "https://raw.githubusercontent.com/%s/main/latest.json" % UPDATE_REPO if UPDATE_REPO else ""
REQUIRE_SIG = True


class UpdateError(Exception):
    pass


def _ver_tuple(v):
    return tuple(int(x) if x.isdigit() else 0 for x in (v or "0").split("."))


def is_newer(remote, local):
    return _ver_tuple(remote) > _ver_tuple(local)


LAST_ERROR = None  # سبب فشل آخر فحص (إن وُجد) — لعرضه للمستخدم بدل رسالة غامضة؛ None يعني فحصاً ناجحاً (وجد تحديثاً أو لا)


LEGACY_BELOW_BUILD = 17763          # أقدم من Windows 10 1809 / Server 2019 (مثل Server 2016) = نسخة Server 2016


def win_build():
    import sys
    try:
        return int(sys.getwindowsversion().build) if sys.platform == "win32" else 0
    except Exception:
        return 0


def pick_build(data, build=None):
    """100.15.1: التحديث يختار لحاله أحدث نسخة تعمل على هذا الجهاز: الحديثة لـ Windows 10 1809+ / Server 2019 / 2022 /
    2025 / Windows 11، ونسخة Server 2016 (مكتبة واجهة متوافقة) لـ Server 2016 و Windows 10 1607–1803. كلتاهما موقّعة."""
    b = win_build() if build is None else build
    if b and b < LEGACY_BELOW_BUILD:
        leg = data.get("legacy")
        if not isinstance(leg, dict):
            return None
        from . import protect
        if REQUIRE_SIG and not protect.verify_update(leg):
            return None
        out = dict(leg); out.setdefault("notes", data.get("notes", "")); out["build"] = "server2016"
        return out
    return data


def check_raw(current_version, timeout=6):
    """ملف التحديث كاملاً (بالنسختين) إن كان أحدث وموقّعاً — للسيرفر الذي ينشر للأجهزة الفرعية."""
    data = check(current_version, timeout, raw=True)
    return data


def check(current_version, timeout=6, raw=False):
    """يرجع dict {version, url, sha256, notes} إن وُجد تحديث أحدث، وإلا None. لا يرمي عند تعذّر الفحص (لا إنترنت مثلاً)،
    لكنه يسجّل السبب في LAST_ERROR حتى تقدر الواجهة تميّز "لا يوجد تحديث" عن "تعذّر الفحص فعلياً"."""
    global LAST_ERROR
    LAST_ERROR = None
    if not MANIFEST_URL:
        LAST_ERROR = "لم يُضبط مستودع التحديث"
        return None
    try:
        with urllib.request.urlopen(MANIFEST_URL + "?t=%d" % int(__import__("time").time() // 60), timeout=timeout) as r:   # 100.24.2: بلا نسخة قديمة مخزّنة
            data = json.loads(r.read().decode("utf-8"))
        if is_newer(data.get("version", "0"), current_version):
            from . import protect
            if REQUIRE_SIG and not protect.verify_update(data):
                LAST_ERROR = "ملف التحديث غير موقّع بمفتاح البرنامج — رُفض لحمايتك"
                return None
            if raw:
                return data
            pick = pick_build(data)
            if pick is None:
                LAST_ERROR = "لا توجد نسخة متوافقة مع نظام ويندوز هذا في ملف التحديث"
            elif not is_newer(pick.get("version", "0"), current_version):
                # 100.51.1: نسخة Server 2016 (legacy) لها رقمها الخاص — لا نقبلها إن كانت أقدم من المثبّتة (منع الرجوع لنسخة قديمة موقّعة)
                return None
            return pick
    except Exception as e:
        LAST_ERROR = "%s: %s" % (type(e).__name__, e)
    return None


def download(info, progress=None, _retry=True):
    """يُنزّل المثبّت لملف مؤقت، يتحقق من SHA-256، ويرجع المسار. يرمي UpdateError عند أي خلل.
    100.24.2: إن لم يُعثر على الملف (404 — نُشرت نسخة أحدث بعد الفحص) يعيد قراءة ملف التحديث وينزّل الأحدث بنفسه."""
    try:
        return _download(info, progress)
    except UpdateError as e:
        if not (_retry and "404" in str(e)):
            raise
        fresh = _fresh_info()
        if fresh and is_newer(info.get("version", "0"), fresh.get("version", "0")):
            fresh = None                                     # 100.51.1: لا رجوع لنسخة أقدم من التي كنا ننزّلها
        if not fresh or (fresh.get("url") == info.get("url") and fresh.get("sha256") == info.get("sha256")):
            raise UpdateError("ملف التحديث غير موجود حالياً — أعد فحص التحديثات بعد دقائق")
        info.clear(); info.update(fresh)                     # الواجهة ترى رقم النسخة الجديدة
        return download(info, progress, _retry=False)


def _fresh_info(min_version="0"):
    """100.51.1: ملف التحديث من جديد — ولا يُقبل إلا بنسخة مساوية أو أحدث من التي كنا ننزّلها (لا رجوع لنسخة أقدم)."""
    try:
        with urllib.request.urlopen(MANIFEST_URL + "?t=%d" % int(__import__("time").time()), timeout=10) as r:
            data = json.loads(r.read().decode("utf-8"))
        from . import protect
        if REQUIRE_SIG and not protect.verify_update(data):
            return None
        pick = pick_build(data)
        if pick is None or is_newer(min_version, pick.get("version", "0")):
            return None
        return pick
    except Exception:
        return None


def _download(info, progress=None):
    url, sha = info.get("url", ""), (info.get("sha256") or "").lower()
    if not url or not sha:
        raise UpdateError("ملف التحديث غير مكتمل")
    # 100.29.2: مجلد جديد خاص بكل تنزيل (mkdtemp) بدل اسم ثابت متوقَّع في TEMP — لا يستطيع برنامج آخر تحضير الملف
    # مسبقاً أو استبداله بين فحص البصمة والتشغيل؛ والاسم من رقم النسخة بعد تنظيفه.
    import re
    folder = tempfile.mkdtemp(prefix="AUREX_upd_", dir=tempfile.gettempdir())
    tmp = os.path.join(folder, "OZ_HR_Update_%s.exe" % re.sub(r"[^0-9A-Za-z._-]", "", str(info.get("version", "x"))))
    h = hashlib.sha256()
    try:
        with urllib.request.urlopen(url, timeout=20) as r, open(tmp, "wb") as f:
            total = int(r.headers.get("Content-Length") or 0)
            done = 0
            while True:
                chunk = r.read(262144)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                done += len(chunk)
                if progress and total:
                    progress(done, total)
    except Exception as e:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise UpdateError("تعذّر التنزيل: %s" % e)
    if h.hexdigest().lower() != sha:
        try:
            os.remove(tmp)
        except OSError:
            pass
        raise UpdateError("ملف التحديث لا يطابق البصمة المتوقعة — أُلغي لحمايتك")
    expect(tmp, sha)
    return tmp


_EXPECTED = {}          # 100.29.2: مسار المثبّت ← البصمة الموقّعة (يُعاد فحصها لحظة التشغيل)


def expect(path, sha256):
    _EXPECTED[os.path.abspath(path)] = (sha256 or "").lower()


def verify_file(path, sha256):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest().lower() == (sha256 or "").lower()


def install_and_restart(installer_path):
    """يشغّل المثبّت بصمت (يبقي بياناتك وترخيصك) ثم يُنهي البرنامج الحالي ليكمل المثبّت ويعيد تشغيله."""
    want = _EXPECTED.get(os.path.abspath(installer_path))
    if want is not None and not verify_file(installer_path, want):         # 100.29.2: تغيّر الملف بعد التنزيل = لا تشغيل
        raise UpdateError("ملف التحديث تغيّر بعد التحقق منه — أُلغي لحمايتك")
    flags = ["/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES", "/RESTARTAPPLICATIONS"]
    if sys.platform == "win32":
        # بدون هذا يرث البرنامج المعاد فتحه متغيرات PyInstaller للنسخة المغلقة فيفشل تشغيله
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
        subprocess.Popen([installer_path] + flags, close_fds=True, env=env)
    else:  # لا يعمل فعلياً إلا على ويندوز؛ هذا فقط حتى لا ينهار الاختبار على غير ويندوز
        pass
    os._exit(0)
