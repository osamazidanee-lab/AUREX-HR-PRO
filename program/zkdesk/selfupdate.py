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


def check(current_version, timeout=6):
    """يرجع dict {version, url, sha256, notes} إن وُجد تحديث أحدث، وإلا None. لا يرمي عند تعذّر الفحص (لا إنترنت مثلاً)،
    لكنه يسجّل السبب في LAST_ERROR حتى تقدر الواجهة تميّز "لا يوجد تحديث" عن "تعذّر الفحص فعلياً"."""
    global LAST_ERROR
    LAST_ERROR = None
    if not MANIFEST_URL:
        LAST_ERROR = "لم يُضبط مستودع التحديث"
        return None
    try:
        with urllib.request.urlopen(MANIFEST_URL, timeout=timeout) as r:
            data = json.loads(r.read().decode("utf-8"))
        if is_newer(data.get("version", "0"), current_version):
            from . import protect
            if REQUIRE_SIG and not protect.verify_update(data):
                LAST_ERROR = "ملف التحديث غير موقّع بمفتاح البرنامج — رُفض لحمايتك"
                return None
            return data
    except Exception as e:
        LAST_ERROR = "%s: %s" % (type(e).__name__, e)
    return None


def download(info, progress=None):
    """يُنزّل المثبّت لملف مؤقت، يتحقق من SHA-256، ويرجع المسار. يرمي UpdateError عند أي خلل."""
    url, sha = info.get("url", ""), (info.get("sha256") or "").lower()
    if not url or not sha:
        raise UpdateError("ملف التحديث غير مكتمل")
    tmp = os.path.join(tempfile.gettempdir(), "OZ_HR_Update_%s.exe" % info.get("version", "x"))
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
    return tmp


def install_and_restart(installer_path):
    """يشغّل المثبّت بصمت (يبقي بياناتك وترخيصك) ثم يُنهي البرنامج الحالي ليكمل المثبّت ويعيد تشغيله."""
    flags = ["/VERYSILENT", "/NORESTART", "/SUPPRESSMSGBOXES", "/RESTARTAPPLICATIONS"]
    if sys.platform == "win32":
        # بدون هذا يرث البرنامج المعاد فتحه متغيرات PyInstaller للنسخة المغلقة فيفشل تشغيله
        env = dict(os.environ, PYINSTALLER_RESET_ENVIRONMENT="1")
        subprocess.Popen([installer_path] + flags, close_fds=True, env=env)
    else:  # لا يعمل فعلياً إلا على ويندوز؛ هذا فقط حتى لا ينهار الاختبار على غير ويندوز
        pass
    os._exit(0)
