"""يضع المفتاح العام (لا سر فيه) وبريد المالك واسم بوت تيليجرام داخل البرنامج.
المصدر: build_config.json أو public_key.txt من مدير التراخيص.
الترتيب: %ZKM_DATA_DIR% ثم %APPDATA%\\ZKLicenseManager ثم جذر المشروع/المستودع."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, ".."))
TARGET = os.path.join(ROOT, "zkapp", "license_pub.py")
sys.path.insert(0, ROOT)
from zkapp import licformat as lf

dirs = []
if os.environ.get("ZKM_DATA_DIR"):
    dirs.append(os.environ["ZKM_DATA_DIR"])
dirs.append(os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKLicenseManager"))
dirs += [ROOT, os.path.abspath(os.path.join(ROOT, ".."))]


def load(d):
    cfg = {}
    p = os.path.join(d, "build_config.json")
    if os.path.exists(p):
        try:
            cfg = json.load(open(p, encoding="utf-8-sig"))
        except Exception:
            print("ERROR: %s is damaged." % p)
            sys.exit(1)
    p2 = os.path.join(d, "public_key.txt")
    if not cfg.get("public_key") and os.path.exists(p2):
        cfg["public_key"] = open(p2).read().strip()
    return cfg


for d in dirs:
    cfg = load(d)
    key = (cfg.get("public_key") or "").strip()
    if not key:
        continue
    try:
        lf.pub_from_text(key)
    except Exception:
        print("ERROR: the public key in %s is damaged." % d)
        sys.exit(1)
    mail = "".join(ch for ch in str(cfg.get("owner_email", "")) if ch.isprintable() and ch not in "\"\\").strip()
    bot = "".join(ch for ch in str(cfg.get("telegram_bot", "")) if ch.isalnum() or ch == "_")
    open(TARGET, "w", encoding="utf-8").write('PUBLIC_KEY = "%s"\nOWNER_EMAIL = "%s"\nTELEGRAM_BOT = "%s"\n' % (key, mail, bot))
    print("Public key embedded from:", d, "| owner email:", mail or "-", "| telegram bot:", bot or "-")
    sys.exit(0)
print("ERROR: public_key.txt / build_config.json not found.")
print("Open 'ZK License Manager' once and create your owner password - it creates your key automatically")
print("then run this build again (build.bat opens the manager for you automatically).")
sys.exit(1)
