# -*- coding: utf-8 -*-
"""6.1.0 — زر «تحديث» لمدير التراخيص: يفحص مستودع التحديثات، ويقبل فقط ملف تحديث موقّع بمفتاح التحديثات
(نفس مفتاح تحديثات البرنامج)، ثم يُنزّل المثبّت ويتحقق من بصمته SHA-256 قبل تشغيله."""
import base64
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import urllib.request

UPDATE_PUB = "B2TZNG5MJAYk6yPfHs4JY/DLNXQ+f+dR1AQyTlNM9Lc="
MANIFEST_URL = "https://raw.githubusercontent.com/osamazidanee-lab/AUREX-HR-PRO-Releases/main/manager/latest.json"


class UpdateError(Exception):
    pass


def _ver(v):
    return tuple(int(x) if x.isdigit() else 0 for x in str(v or "0").split("."))


def payload(m):
    return ("AUREXMGR1|%s|%s|%s" % (m.get("version", ""), m.get("url", ""), (m.get("sha256") or "").lower())).encode("utf-8")


def verify(m, pub_b64=None):
    from cryptography.exceptions import InvalidSignature
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PublicKey
    try:
        Ed25519PublicKey.from_public_bytes(base64.b64decode(pub_b64 or UPDATE_PUB)).verify(base64.b64decode(m.get("sig") or ""), payload(m))
        return True
    except (InvalidSignature, ValueError, TypeError):
        return False


def check(current, opener=None, timeout=8):
    """يرجع بيانات التحديث إن وُجد إصدار أحدث موقّع، أو None. يرمي UpdateError عند تعذّر الفحص."""
    op = opener or urllib.request.urlopen
    try:
        with op(urllib.request.Request(MANIFEST_URL, headers={"User-Agent": "AUREX-License-Manager"}), timeout=timeout) as r:
            m = json.loads(r.read().decode("utf-8"))
    except Exception as e:
        raise UpdateError("تعذّر الاتصال بخادم التحديثات: %s" % str(e)[:120])
    if _ver(m.get("version")) <= _ver(current):
        return None
    if not verify(m):
        raise UpdateError("ملف التحديث غير موقّع بمفتاحك — رُفض لحمايتك")
    return m


def download(m, progress=None, opener=None):
    op = opener or urllib.request.urlopen
    path = os.path.join(tempfile.gettempdir(), "AUREX_License_Manager_Update_%s.exe" % m.get("version", "x"))
    h = hashlib.sha256()
    try:
        with op(urllib.request.Request(m["url"], headers={"User-Agent": "AUREX-License-Manager"}), timeout=30) as r, open(path, "wb") as f:
            total = int(getattr(r, "headers", {}).get("Content-Length") or 0); done = 0
            while True:
                chunk = r.read(262144)
                if not chunk:
                    break
                f.write(chunk); h.update(chunk); done += len(chunk)
                if progress and total:
                    progress(done, total)
    except Exception as e:
        raise UpdateError("تعذّر التنزيل: %s" % str(e)[:120])
    if h.hexdigest().lower() != (m.get("sha256") or "").lower():
        try:
            os.remove(path)
        except OSError:
            pass
        raise UpdateError("الملف المُنزّل لا يطابق البصمة الموقّعة — أُلغي لحمايتك")
    return path


def install(path):
    """يشغّل المثبّت (يحتفظ بمفتاحك وعملائك في %APPDATA%) ويغلق المدير ليكمل التثبيت."""
    if sys.platform == "win32":
        subprocess.Popen([path, "/SILENT", "/NORESTART", "/SUPPRESSMSGBOXES"], close_fds=True)
    os._exit(0)
