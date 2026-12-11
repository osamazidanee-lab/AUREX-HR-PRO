# -*- coding: utf-8 -*-
"""يوقّع ملف تحديث مدير التراخيص (manager/latest.json) بمفتاح التحديثات من سر GitHub: UPDATE_SIGN_KEY.
الاستعمال: python sign_manifest.py <المثبّت> <الإصدار> <الرابط> <الخرج>"""
import base64, hashlib, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from zkmanager import updater

raw = (os.environ.get("UPDATE_SIGN_KEY") or "").strip()
if not raw:
    sys.exit("UPDATE_SIGN_KEY غير موجود")
k = Ed25519PrivateKey.from_private_bytes(base64.b64decode(raw))
exe, ver, url, out = sys.argv[1:5]
m = {"version": ver, "url": url, "sha256": hashlib.sha256(open(exe, "rb").read()).hexdigest(),
     "notes": "مدير التراخيص %s: كود إدارة SQL Server، إلغاء التراخيص عن بعد، وزر التحديث." % ver}
m["sig"] = base64.b64encode(k.sign(updater.payload(m))).decode()
assert updater.verify(m), "المفتاح لا يطابق المفتاح العام المدمج بالمدير"
json.dump(m, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("signed", ver)
