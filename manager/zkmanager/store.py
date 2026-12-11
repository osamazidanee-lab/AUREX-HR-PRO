"""تخزين مدير التراخيص: المفتاح الخاص وسجل العملاء مشفّران بـ AES-256-GCM بمفتاح مشتق من كلمة سر المالك (scrypt)."""
import base64, json, os, secrets, sys, threading, time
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
EMAILFILE = os.path.join(DATA_DIR, "owner_email.txt")
BUILDCFG = os.path.join(DATA_DIR, "build_config.json")
MIN_PW = 10


class BadPassword(Exception):
    pass


class BackupsExist(Exception):
    """يوجد نسخ احتياطية سابقة لكن لا يوجد مفتاح: إنشاء مفتاح جديد يبطل كل أكواد العملاء."""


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


def read_owner_file(path, phrase):
    """يفتح ملف مفتاح المالك (.zkowner) بعبارته ويرجع بذرة المفتاح الخاص (32 بايت). يرمي BadPassword/ValueError."""
    try:
        j = json.load(open(path, encoding="utf-8"))
        salt, blob = base64.b64decode(j["salt"]), base64.b64decode(j["blob"])
    except Exception:
        raise ValueError("ملف مفتاح المالك غير صالح")
    key = Scrypt(salt=salt, length=32, n=2 ** 15, r=8, p=1).derive(phrase.strip().upper().encode("utf-8"))
    return _dec(key, blob, b"zkowner-v1")


def initialized():
    return all(os.path.exists(p) for p in (META, KEYFILE, REGFILE))


class Vault:
    """يُفتح بكلمة السر؛ يحتفظ بالمفاتيح في الذاكرة فقط."""

    def __init__(self):
        self.master = None
        self.priv = None
        self.reg = None
        self.opened = 0
        self.mu = threading.RLock()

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
    def create(self, pw, force=False, seed=None):
        if initialized():
            raise RuntimeError("المدير مُهيّأ مسبقاً")
        if not force and list_backups():
            raise BackupsExist()
        if len(pw) < MIN_PW:
            raise ValueError("كلمة السر لا تقل عن %d أحرف" % MIN_PW)
        salt = os.urandom(16)
        self.master = _master(pw, salt)
        priv = Ed25519PrivateKey.from_private_bytes(seed) if seed else Ed25519PrivateKey.generate()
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

    def key_id(self):
        return lf.key_id(lf.b32d(self.public_text()))

    def matches_program(self):
        from .expected_key import EXPECTED_PUB
        return self.public_text() == EXPECTED_PUB

    def replace_key(self, seed):
        """يستبدل مفتاح التوقيع بمفتاح مالك مستورد (يبقى العملاء في السجل لكن أكوادهم القديمة تبطل)."""
        self._need()
        priv = Ed25519PrivateKey.from_private_bytes(seed)
        raw = priv.private_bytes(serialization.Encoding.Raw, serialization.PrivateFormat.Raw, serialization.NoEncryption())
        with self.mu:
            self.priv = priv
            _atomic(KEYFILE, _enc(_sub(self.master, b"owner"), raw, b"owner"))
            _atomic(PUBFILE, (self.public_text() + "\n").encode())
            self.reg["log"].append({"ts": datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "what": "استيراد مفتاح المالك: " + self.key_id()})
            self._save_reg_unlocked()
        self.write_build_config(); self.auto_backup()

    def _save_reg(self):
        with self.mu:
            self._save_reg_unlocked()
        self.auto_backup()

    def _save_reg_unlocked(self):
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

    def auto_backup(self, keep=20):
        """ملف .zkvault جديد بعد كل تغيير في مجلد النسخ (آخر `keep` ملفاً). لا يوقف العمل إن فشل الحفظ."""
        if not self.unlocked:
            return None
        try:
            d = backup_dir()
            path = os.path.join(d, "ZKM-%s.zkvault" % datetime.now().strftime("%Y%m%d-%H%M%S"))
            n = 1
            while os.path.exists(path):
                n += 1; path = os.path.join(d, "ZKM-%s-%d.zkvault" % (datetime.now().strftime("%Y%m%d-%H%M%S"), n))
            _atomic(path, self.export_backup())
            for old in [x[3] for x in list_backups()][keep:]:
                try:
                    os.remove(old)
                except OSError:
                    pass
            self.backup_error = ""
            return path
        except Exception as e:
            self.backup_error = str(e)
            return None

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

    def issue(self, cid, customer, mid, expiry, features, max_emp, max_dev, phone="", notes="", with_db=True, email=""):
        """يصدر ترخيصاً جديداً (cid=None) أو يجدد/يعدّل ترخيصاً موجوداً."""
        self._need()
        with self.mu:
            return self._issue(cid, customer, mid, expiry, features, max_emp, max_dev, phone, notes, with_db, email)

    def _issue(self, cid, customer, mid, expiry, features, max_emp, max_dev, phone, notes, with_db, email):
        mid = lf.fmt_mid(lf.mid_bytes(mid))
        features = [f for f in features if f in lf.FKEYS]
        if not features:
            raise lf.LicError("اختر ميزة واحدة على الأقل")
        if not customer.strip():
            raise lf.LicError("اسم العميل مطلوب")
        act = lf.make_activation(self.priv, mid, expiry, features, max_emp, max_dev, customer)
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
        c.update(customer=customer.strip()[:60], mid=mid, phone=phone.strip()[:30], email=(email or c.get("email", "")).strip()[:80], notes=notes.strip()[:500], exp=entry["exp"],
                 features=features, max_emp=int(max_emp), max_dev=int(max_dev), activation=act, serial=lf.parse_activation(act, self.priv.public_key())["serial"])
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

    def update_info(self, cid, phone, notes, email=None):
        c = self.get(cid)
        if c:
            c["phone"], c["notes"] = phone.strip()[:30], notes.strip()[:500]
            if email is not None:
                c["email"] = email.strip()[:80]
            self._save_reg()

    # ---------------------------------------------------------- إعدادات البريد
    def settings(self):
        self._need()
        return self.reg.setdefault("settings", {})

    def save_settings(self, owner_email, smtp):
        st = self.settings()
        st["owner_email"] = owner_email.strip()[:80]
        keep_pw = st.get("smtp", {}).get("password", "")
        smtp = dict(smtp)
        if not smtp.get("password"):
            smtp["password"] = keep_pw          # لا تمسح كلمة السر إن تُركت الخانة فارغة
        st["smtp"] = smtp
        self._save_reg()
        _atomic(EMAILFILE, (st["owner_email"] + "\n").encode("utf-8"))
        self.write_build_config()

    def tg(self):
        self._need()
        return self.settings().setdefault("tg", {"enabled": False, "token": "", "bot": "", "owner": 0, "bind": "", "mode": "ask", "months": 12, "preset": "full"})

    def save_tg(self, **kw):
        with self.mu:
            self.tg().update(kw)
            self._save_reg_unlocked()
            if "bot" in kw:
                self.write_build_config()

    # ---------------------------------------------------------- استقبال طلبات التفعيل تلقائياً بالبريد (IMAP)
    def imap(self):
        """إعدادات صندوق استقبال طلبات التفعيل. يستعمل نفس مستخدم وكلمة سر SMTP (نفس صندوق البريد) —
        لا داعٍ لتكرار حفظ كلمة السر مرتين؛ هذا القسم يحفظ فقط ما يخص القراءة (الخادم والمنفذ والمجلد)."""
        self._need()
        return self.settings().setdefault("imap", {"enabled": False, "host": "", "port": 993, "folder": "INBOX"})

    def save_imap(self, **kw):
        with self.mu:
            self.imap().update(kw)
            self._save_reg_unlocked()

    def write_build_config(self):
        """ملف غير سري يلتقطه البناء: المفتاح العام + بريد المالك + اسم بوت تيليجرام."""
        st = self.settings()
        cfg = {"public_key": self.public_text(), "owner_email": st.get("owner_email", ""), "telegram_bot": st.get("tg", {}).get("bot", "")}
        _atomic(BUILDCFG, json.dumps(cfg, ensure_ascii=False, indent=1).encode("utf-8"))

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

    # ---------------------------------------------------------- 6.1.0: كود إدارة SQL Server (للبرنامج 100.12.0+)
    def sqlcode_for(self, mid, day=None):
        """كود المالك لفتح «إدارة SQL Server» داخل برنامج الزبون: لهذا الجهاز فقط، صالح 48 ساعة."""
        self._need()
        mid = lf.fmt_mid(lf.mid_bytes(mid))
        code = lf.make_sqlcode(self.priv, mid, day)
        self._log("إصدار كود إدارة SQL Server للجهاز %s" % mid); self._save_reg()
        return "[%s]\n%s\n\n%s" % (lf.TAG_SQL, code, lf.key_id(self.public_text()))

    # ---------------------------------------------------------- 6.1.0: إلغاء التراخيص عن بعد (للبرنامج 100.13.0+)
    def serials_of(self, c):
        out = [c["serial"]] if c.get("serial") else []
        pub = self.priv.public_key()
        for h in c.get("history") or []:
            try:
                s = lf.parse_activation(h.get("activation", ""), pub)["serial"]
            except Exception:
                continue
            if s not in out:
                out.append(s)
        return out

    def revoked(self):
        self._need()
        return self.reg.setdefault("revoked", [])

    def revoke(self, cid, flag=True):
        """يلغي (أو يعيد) كل تراخيص العميل. يُطبَّق عند الزبون بعد نشر القائمة."""
        self._need()
        with self.mu:
            c = self.get(cid)
            if not c:
                return []
            ss = self.serials_of(c); rv = set(self.revoked())
            rv = (rv | set(ss)) if flag else (rv - set(ss))
            self.reg["revoked"] = sorted(rv); c["revoked"] = bool(flag)
            self.reg["revoked_dirty"] = True
            self._log(("إلغاء ترخيص: " if flag else "إعادة ترخيص: ") + c["customer"])
            self._save_reg_unlocked()
            return ss

    def revoked_doc(self):
        """القائمة الموقّعة بمفتاحك (revoked.json): البرنامج يرفض أي قائمة غير موقّعة منك."""
        import base64
        self._need()
        serials = sorted(self.revoked())
        ts = datetime.now().strftime("%Y-%m-%dT%H:%M:%S")
        sig = base64.b64encode(self.priv.sign(lf.revoked_payload(serials, ts))).decode()
        return {"serials": serials, "ts": ts, "sig": sig}

    def gh(self):
        self._need()
        return self.settings().setdefault("github", {"token": "", "repo": "osamazidanee-lab/AUREX-HR-PRO-Releases"})

    def save_gh(self, token=None, repo=None):
        with self.mu:
            g = self.gh()
            if token is not None:
                g["token"] = token.strip()
            if repo:
                g["repo"] = repo.strip()
            self._save_reg_unlocked()

    def publish_revoked(self, opener=None):
        """ينشر revoked.json مباشرة على مستودع التحديثات (GitHub) بالتوكن المحفوظ. يرجع عدد الأكواد الملغاة."""
        import base64, urllib.request
        g = self.gh()
        if not g.get("token"):
            raise lf.LicError("أضف توكن GitHub من «الإعدادات» أولاً، أو احفظ الملف وارفعه يدوياً")
        doc = self.revoked_doc()
        url = "https://api.github.com/repos/%s/contents/revoked.json" % g["repo"]
        hdr = {"Authorization": "Bearer " + g["token"], "Accept": "application/vnd.github+json", "User-Agent": "AUREX-License-Manager"}
        op = opener or urllib.request.urlopen
        sha = None
        try:
            with op(urllib.request.Request(url, headers=hdr), timeout=15) as r:
                sha = json.loads(r.read().decode("utf-8")).get("sha")
        except Exception:
            sha = None
        body = {"message": "revoked list %s" % doc["ts"], "content": base64.b64encode(json.dumps(doc, ensure_ascii=False, indent=1).encode("utf-8")).decode()}
        if sha:
            body["sha"] = sha
        req = urllib.request.Request(url, data=json.dumps(body).encode("utf-8"), headers=dict(hdr, **{"Content-Type": "application/json"}), method="PUT")
        with op(req, timeout=20) as r:
            r.read()
        with self.mu:
            self.reg["revoked_dirty"] = False
            self._log("نشر قائمة التراخيص الملغاة (%d)" % len(doc["serials"]))
            self._save_reg_unlocked()
        return len(doc["serials"])


def public_key_path():
    return PUBFILE


# ---------------------------------------------------------- مجلد النسخ الاحتياطية (الملف .zkvault هو الأساس)
BACKUPCFG = os.path.join(DATA_DIR, "backup_dir.txt")


def backup_dir():
    d = os.environ.get("ZKM_BACKUP_DIR")
    if not d:
        try:
            d = open(BACKUPCFG, encoding="utf-8").read().strip()
        except OSError:
            d = ""
    if not d:
        d = os.path.join(DATA_DIR, "backups") if os.environ.get("ZKM_DATA_DIR") else os.path.join(os.path.expanduser("~"), "Documents", "ZKManagerBackups")
    os.makedirs(d, exist_ok=True)
    return d


def set_backup_dir(d):
    os.makedirs(d, exist_ok=True)
    open(BACKUPCFG, "w", encoding="utf-8").write(d)


def is_cloud_synced(d):
    """تخمين بسيط: هل المسار داخل مجلد Google Drive أو OneDrive معروف على هذا الجهاز؟"""
    low = (d or "").lower()
    return any(k in low for k in ("google drive", "googledrive", "onedrive", "icloud", "dropbox"))


def list_backups():
    """[(اسم، تاريخ، حجم KB، مسار)] الأحدث أولاً. يقبل .zkvault وملفات .zkmbackup القديمة."""
    out = []
    try:
        d = backup_dir()
        for x in os.listdir(d):
            if x.endswith((".zkvault", ".zkmbackup")):
                fp = os.path.join(d, x); st = os.stat(fp)
                out.append((x, datetime.fromtimestamp(st.st_mtime).strftime("%Y-%m-%d %H:%M"), max(1, st.st_size // 1024), fp, st.st_mtime))
    except OSError:
        pass
    out.sort(key=lambda r: r[4], reverse=True)
    return [r[:4] for r in out]


def backup_age_days():
    """أيام منذ آخر نسخة (None = لا توجد نسخ)."""
    try:
        t = max(os.stat(r[3]).st_mtime for r in list_backups())
    except ValueError:
        return None
    return (time.time() - t) / 86400
