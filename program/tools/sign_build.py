# -*- coding: utf-8 -*-
"""100.13.0 — توقيع البناء بمفتاح التحديثات (من سر GitHub: UPDATE_SIGN_KEY، Ed25519 خام بترميز base64):

  python tools/sign_build.py integrity <مجلد البرنامج>          → يكتب integrity.json (بصمات كل الوحدات المترجمة + توقيع)
  python tools/sign_build.py manifest <المثبّت> <الإصدار> <الرابط> <ملف الملاحظات> <ملف الخرج>
                                                                → يكتب latest.json موقّعاً

بدون المفتاح يفشل البناء عمداً: لا يُنشر أبداً إصدار غير موقّع."""
import base64
import hashlib
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def _key():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    raw = (os.environ.get("UPDATE_SIGN_KEY") or "").strip()
    if not raw:
        sys.exit("UPDATE_SIGN_KEY غير موجود — أضفه بأسرار المستودع (Settings → Secrets → Actions)")
    return Ed25519PrivateKey.from_private_bytes(base64.b64decode(raw))


def _check_pub(k):
    """المفتاح لازم يطابق المفتاح العام المدمج بالبرنامج، وإلا كل التحديثات سترفض عند الزبائن."""
    from cryptography.hazmat.primitives import serialization as s
    from zkdesk import protect
    pub = base64.b64encode(k.public_key().public_bytes(s.Encoding.Raw, s.PublicFormat.Raw)).decode()
    if protect.UPDATE_PUB != pub:
        sys.exit("UPDATE_SIGN_KEY لا يطابق UPDATE_PUB المدمج بالبرنامج")


def integrity(root):
    from zkdesk import protect
    k = _key()
    doc = protect.make_manifest(root, lambda b: base64.b64encode(k.sign(b)).decode())
    if len(doc["mods"]) < 10:
        sys.exit("لم تُترجم وحدات البرنامج (شغّل tools/cybuild.py أولاً)")
    json.dump(doc, open(os.path.join(root, "integrity.json"), "w", encoding="utf-8"), ensure_ascii=False)
    print("integrity: %d modules signed" % len(doc["mods"]))


def manifest(exe, version, url, notes_file, out):
    from zkdesk import protect
    k = _key()
    h = hashlib.sha256(open(exe, "rb").read()).hexdigest().lower()
    m = {"version": version, "url": url, "sha256": h, "notes": open(notes_file, encoding="utf-8").read().strip()}
    m["sig"] = base64.b64encode(k.sign(protect.manifest_payload(m))).decode()
    assert protect.verify_update(m), "التوقيع لا يطابق المفتاح العام المدمج"
    json.dump(m, open(out, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("manifest signed:", version, h)


def legacy(exe, version, url, latest):
    """يضيف نسخة Server 2016 (موقّعة بنفس المفتاح) داخل latest.json تحت "legacy"."""
    from zkdesk import protect
    k = _key()
    h = hashlib.sha256(open(exe, "rb").read()).hexdigest().lower()
    m = {"version": version, "url": url, "sha256": h}
    m["sig"] = base64.b64encode(k.sign(protect.manifest_payload(m))).decode()
    assert protect.verify_update(m), "التوقيع لا يطابق المفتاح العام المدمج"
    doc = json.load(open(latest, encoding="utf-8")); doc["legacy"] = m
    json.dump(doc, open(latest, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print("legacy signed:", version, h)


if __name__ == "__main__":
    cmd = sys.argv[1]
    if cmd == "integrity":
        _check_pub(_key()); integrity(os.path.abspath(sys.argv[2]))
    elif cmd == "manifest":
        manifest(*sys.argv[2:7])
    elif cmd == "legacy":
        legacy(*sys.argv[2:6])
    else:
        sys.exit(__doc__)
