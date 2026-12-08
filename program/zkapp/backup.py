"""نسخ احتياطي: يدوي مشفّر بكلمة سر (Fernet + scrypt)، وتلقائي يومي مشفّر بمفتاح القاعدة نفسها."""
import base64, glob, hashlib, os, shutil, threading, time
from datetime import datetime
from cryptography.fernet import Fernet, InvalidToken
from . import db
from .config import BACKUP_DIR, DB_PATH

MAGIC = b"ZKB3"


def _key(password, salt):
    return base64.urlsafe_b64encode(hashlib.scrypt(password.encode(), salt=salt, n=2 ** 15, r=8, p=1, dklen=32, maxmem=64 * 1024 * 1024))


def make_encrypted(password):
    data = db.snapshot()
    salt = os.urandom(16)
    return MAGIC + salt + Fernet(_key(password, salt)).encrypt(data)


def restore_encrypted(blob, password):
    if blob[:4] != MAGIC:
        raise ValueError("الملف ليس نسخة احتياطية صالحة")
    try:
        data = Fernet(_key(password, blob[4:20])).decrypt(blob[20:])
    except InvalidToken:
        raise ValueError("كلمة السر خاطئة أو الملف تالف")
    db.replace_all(data)


def auto_backup(keep=14):
    db.flush(force=True)
    name = os.path.join(BACKUP_DIR, "auto_%s.zkdb" % datetime.now().strftime("%Y%m%d"))
    shutil.copyfile(DB_PATH, name + ".tmp")       # نسخة مشفّرة أصلاً بمفتاح القاعدة؛ تُحدَّث كل 6 ساعات
    os.replace(name + ".tmp", name)
    for old in sorted(glob.glob(os.path.join(BACKUP_DIR, "auto_*.zkdb")))[:-keep]:
        try:
            os.remove(old)
        except OSError:
            pass


def list_auto():
    return sorted((os.path.basename(f) for f in glob.glob(os.path.join(BACKUP_DIR, "auto_*.zkdb"))), reverse=True)


def restore_auto(name):
    if name not in list_auto():
        raise ValueError("النسخة غير موجودة")
    with open(os.path.join(BACKUP_DIR, name), "rb") as f:
        data = db.unseal(f.read(), db._key)       # نفس مفتاح القاعدة الحالية
    db.replace_all(data)


def start_background():
    def loop():
        while True:
            try:
                auto_backup()
            except Exception:
                pass
            time.sleep(6 * 3600)
    threading.Thread(target=loop, daemon=True, name="auto-backup").start()
