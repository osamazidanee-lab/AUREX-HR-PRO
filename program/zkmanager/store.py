"""تخزين مدير التراخيص: المفتاح الخاص وسجل العملاء مشفّران بـ AES-256-GCM بمفتاح مشتق من كلمة سر المالك (scrypt)."""
import base64, json, os, secrets, sys, time
from datetime import date, datetime
from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
from zkapp import licformat as lf

APP_NAME = "ZKLicenseManager"
DATA_DIR = os.environ.get("ZKM_DATA_DIR") or os.path.join(
    os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), APP_NAME)
os.makedirs(DATA_DIR, exist_ok=True)
META = os.path.join(DATA_DIR, "meta.json")
KEYFILE = os.path.join(DATA_DIR, "owner_key.enc")
REGFILE = os.path.join(DATA_DIR, "customers.enc")
PUBFILE = os.path.join(DATA_DIR, "public_key.txt")
MIN_PW = 10


class BadPassword(Exception):
    pass


class Locked(Exception):
    pass


def _b64(b):
    return base64.b64encode(b).decode()


def _atomic(path, data):
    if os.path.exists(path):
        try:
            with open(path, "rb") as f, open(path + ".bak", "wb") as g:
                g.write(f.read())
        except OSError:
            pass
    tmp = path + ".tmp"
    with open(tmp, "wb") as f:
        f.write(data)
        f.flush()
        os.fsync(f.fileno())
    os.replace(tmp, path)


def _master(pw, salt):
    return Scrypt(salt=salt, length=32, n=2 ** 15, r=8, p=1).derive(pw.encode("utf-8"))


def _sub(master, info):
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=None, info=info).derive(master)


def _enc(key, data, aad):
    n = os.urandom(12)
    return n + AESGCM(key).encrypt(n, data, aad)


def _dec(key, blob, aad):
    try:
        return AESGCM(key).decrypt(blob[:12], blob[12:], aad)
    except InvalidTag:
        raise BadPassword()


def initialized():
    return all(os.path.exists(p) for p in (META, KEYFILE, REGFILE))


class Vault:
    """يُفتح بكلمة السر؛ يحتفظ بالمفاتيح في الذاكرة فقط."""

    def __init__(self):
        self.master = None
        self.priv = None
        self.reg = None
        self.opened = 0

    # ---------------------------------------------------------- حالة
    @property
    def unlocked(self):
        return self.master is not None

    def lock(self):
        self.master = self.priv = self.reg = None

    def _need(self):
        if not self.unlocked:
            raise Locked()

    # ---------------------------------------------------------- إنشاء / فتح
    def create(self, pw):
        if initialized():
            raise RuntimeError("المدير مُهيّأ مسبقاً")
        if len(pw) < MIN_PW:
            raise ValueError("كلمة السر لا تقل عن %d أحرف" % MIN_PW)
        salt = os.urandom(16)
        self.master = _master(pw, salt)
        priv = Ed25519PrivateKey.generate()
        raw = priv.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        pub = priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)
        self.priv, self.reg = priv, {"v": 1, "customers": [], "log": []}
        _atomic(META, json.dumps({"v": 1, "salt": _b64(salt), "check": _b64(_enc(_sub(self.master, b"check"), b"zkm-ok", b"check"))}).encode())
        _atomic(KEYFILE, _enc(_sub(self.master, b"owner"), raw, b"owner"))
        _atomic(PUBFILE, (lf.b32(pub) + "\n").encode())
        self._save_reg()
        self.opened = time.time()

    def unlock(self, pw):
        m = json.load(open(META, encoding="utf-8"))
        master = _master(pw, base64.b64decode(m["salt"]))
        _dec(_sub(master, b"check"), base64.b64decode(m["check"]), b"check")      # يرمي BadPassword
        raw = _dec(_sub(master, b"owner"), open(KEYFILE, "rb").read(), b"owner")
        reg = json.loads(_dec(_sub(master, b"registry"), open(REGFILE, "rb").read(), b"registry"))
        self.master, self.priv, self.reg = master, Ed25519PrivateKey.from_private_bytes(raw), reg
        self.opened = time.time()
        if not os.path.exists(PUBFILE):
            _atomic(PUBFILE, (self.public_text() + "\n").encode())

    def public_text(self):
        self._need()
        return lf.b32(self.priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))

    def _save_reg(self):
        _atomic(REGFILE, _enc(_sub(self.master, b"registry"), json.dumps(self.reg, ensure_ascii=False).encode("utf-8"), b"registry"))

    def change_password(self, old, new):
        self._need()
        if len(new) < MIN_PW:
            raise ValueError("كلمة السر الجديدة لا تقل عن %d أحرف" % MIN_PW)
        m = json.load(open(META, encoding="utf-8"))
        _dec(_sub(_master(old, base64.b64decode(m["salt"])), b"check"), base64.b64decode(m["check"]), b"check")
        raw = self.priv.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        salt = os.urandom(16)
        self.master = _master(new, salt)
        _atomic(KEYFILE, _enc(_sub(self.master, b"owner"), raw, b"owner"))
        self._save_reg()
        _atomic(META, json.dumps({"v": 1, "salt": _b64(salt), "check": _b64(_enc(_sub(self.master, b"check"), b"zkm-ok", b"check"))}).encode())

    # ---------------------------------------------------------- نسخة احتياطية
    def export_backup(self):
        self._need()
        return json.dumps({"zkm_backup": 1, "meta": _b64(open(META, "rb").read()), "key": _b64(open(KEYFILE, "rb").read()),
                           "reg": _b64(open(REGFILE, "rb").read())}).encode()

    def import_backup(self, blob, pw):
        d = json.loads(blob)
        if d.get("zkm_backup") != 1:
            raise ValueError("ملف النسخة غير صحيح")
        meta, key, reg = (base64.b64decode(d[k]) for k in ("meta", "key", "reg"))
        m = json.loads(meta)
        master = _master(pw, base64.b64decode(m["salt"]))
        _dec(_sub(master, b"check"), base64.b64decode(m["check"]), b"check")
        raw = _dec(_sub(master, b"owner"), key, b"owner")
        _dec(_sub(master, b"registry"), reg, b"registry")
        priv = Ed25519PrivateKey.from_private_bytes(raw)
        _atomic(META, meta)
        _atomic(KEYFILE, key)
        _atomic(REGFILE, reg)
        _atomic(PUBFILE, (lf.b32(priv.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw)) + "\n").encode())
        self.lock()
        self.unlock(pw)

    # ---------------------------------------------------------- التراخيص
    def customers(self):
        self._need()
        return self.reg["customers"]

    def get(self, cid):
        return next((c for c in self.customers() if c["id"] == cid), None)

    def _log(self, what):
        self.reg["log"].append({"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "what": what})
        self.reg["log"] = self.reg["log"][-500:]

    def issue(self, cid, customer, mid, expiry, features, max_emp, max_dev, phone="", notes="", with_db=True):
        """يصدر ترخيصاً جديداً (cid=None) أو يجدد/يعدّل ترخيصاً موجوداً."""
        self._need()
        mid = lf.fmt_mid(lf.mid_bytes(mid))
        features = [f for f in features if f in lf.FKEYS]
        if not features:
            raise lf.LicError("اختر ميزة واحدة على الأقل")
        if not customer.strip():
            raise lf.LicError("اسم العميل مطلوب")
        act = lf.make_activation(self.priv, mid, expiry, features, max_emp, max_dev, customer)
        dbc = lf.make_dbcode(self.priv, mid)
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        entry = {"ts": now, "exp": expiry.isoformat() if expiry else None, "features": features, "max_emp": int(max_emp),
                 "max_dev": int(max_dev), "activation": act}
        c = self.get(cid) if cid else None
        if c is None:
            c = {"id": secrets.token_hex(6), "history": [], "archived": False, "created": now}
            self.reg["customers"].append(c)
            self._log("إصدار ترخيص جديد: %s (%s)" % (customer, mid))
        else:
            self._log("تجديد/تعديل ترخيص: %s (%s)" % (customer, mid))
        c.update(customer=customer.strip()[:60], mid=mid, phone=phone.strip()[:30], notes=notes.strip()[:500], exp=entry["exp"],
                 features=features, max_emp=int(max_emp), max_dev=int(max_dev), activation=act, dbcode=dbc)
        c["history"].append(entry)
        self._save_reg()
        return c

    def set_archived(self, cid, flag):
        c = self.get(cid)
        if c:
            c["archived"] = bool(flag)
            self._log(("أرشفة " if flag else "إلغاء أرشفة ") + c["customer"])
            self._save_reg()

    def delete(self, cid):
        c = self.get(cid)
        if c:
            self.reg["customers"].remove(c)
            self._log("حذف سجل: %s" % c["customer"])
            self._save_reg()

    def update_info(self, cid, phone, notes):
        c = self.get(cid)
        if c:
            c["phone"], c["notes"] = phone.strip()[:30], notes.strip()[:500]
            self._save_reg()

    @staticmethod
    def status(c):
        if c.get("archived"):
            return "archived"
        if not c.get("exp"):
            return "active"
        d = (date.fromisoformat(c["exp"]) - date.today()).days
        return "expired" if d < 0 else "soon" if d <= 30 else "active"

    def dbcode_for(self, mid):
        self._need()
        return lf.make_dbcode(self.priv, lf.fmt_mid(lf.mid_bytes(mid)))

    # ---------------------------------------------------------- 100.13.0: إلغاء التراخيص عن بعد
    def serials_of(self, c):
        out = []
        pub = self.priv.public_key()
        for h in [c] + list(c.get("history") or []):
            try:
                s = lf.parse_activation(h.get("activation", ""), pub)["serial"]
            except Exception:
                continue
            if s not in out:
                out.append(s)
        return out

    def revoke(self, cid, flag=True):
        """يلغي (أو يعيد) كل تراخيص هذا العميل. القائمة تُنشر بملف revoked.json موقّع بمفتاحك."""
        self._need()
        c = self.get(cid)
        if not c:
            return []
        rv = set(self.reg.setdefault("revoked", []))
        ss = self.serials_of(c)
        rv = (rv | set(ss)) if flag else (rv - set(ss))
        self.reg["revoked"] = sorted(rv); c["revoked"] = bool(flag)
        self._log(("إلغاء ترخيص " if flag else "إعادة ترخيص ") + c["customer"])
        self._save_reg()
        return ss

    def revoked_doc(self):
        """ملف revoked.json الموقّع: يُرفع لمستودع التحديثات فيتوقف كل ترخيص فيه عند أول اتصال بالإنترنت."""
        import base64
        self._need()
        serials = sorted(self.reg.get("revoked", []))
        ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        sig = base64.b64encode(self.priv.sign(lf.revoked_payload(serials, ts))).decode()
        return {"serials": serials, "ts": ts, "sig": sig}

    def sqlcode_for(self, mid, day=None):
        """كود المالك لفتح لوحة إدارة SQL Server بجهاز الزبون (صالح 48 ساعة)."""
        self._need()
        return lf.make_sqlcode(self.priv, lf.fmt_mid(lf.mid_bytes(mid)), day)


def public_key_path():
    return PUBFILE
