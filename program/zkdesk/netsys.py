"""نظام الشبكة (10.12.0): جهاز رئيسي عليه SQL Server وأجهزة فرعية تتصل به على نفس الشبكة.

الأدوار (تُحفظ محلياً بملف conn.json لكل جهاز، لا بالقاعدة المشتركة):
  single  — قاعدة محلية (SQLite) على هذا الجهاز وحده (الوضع السابق).
  main    — الجهاز الرئيسي: عليه SQL Server والقاعدة، ويقوم وحده بالأعمال الآلية (السحب التلقائي، تيليجرام،
            خادم الجوال، النسخ الاحتياطي المجدول).
  branch  — جهاز فرعي: يتصل بقاعدة الرئيسي عبر الشبكة، كل الشاشات والصلاحيات تعمل، والأعمال الآلية متوقفة
            حتى لا تتكرر التقارير والسحب.

ربط جهاز فرعي = «رمز ربط» يصدره الرئيسي محمياً برقم سري (PIN): فيه عنوان السيرفر وحساب الاتصال ومفتاح
تشفير البيانات (نفس المفتاح حتى تُقرأ الحقول المشفّرة كالرواتب). الرمز مشفّر AES-GCM بمفتاح scrypt من الـ PIN،
فبدون الرقم السري لا قيمة له. لا يُرسَل أي شيء عبر الإنترنت.

تثبيت SQL Server 2025 Express (مجاني، حتى 50 جيجا لكل قاعدة) يتم من روابط مايكروسوفت الرسمية: المُنزّل الصغير
SQL2025-SSEI-Expr.exe ينزّل حزمة التثبيت، ثم تثبيت صامت بنسخة SQLEXPRESS على المنفذ 1433 مع فتح الجدار الناري."""
import base64, hashlib, json, os, re, secrets, socket, sys, tempfile
from datetime import datetime

ROLES = {"single": "جهاز منفرد (قاعدة محلية)", "main": "الجهاز الرئيسي (السيرفر)", "branch": "جهاز فرعي"}
SQL_SSEI_URL = "https://download.microsoft.com/download/7ab8f535-7eb8-4b16-82eb-eca0fa2d38f3/SQL2025-SSEI-Expr.exe"
# 100.15.1: SQL Server 2025 لا يدعم Windows Server 2016 (ولا Windows 10 قبل 1809) — هناك نثبّت SQL Server 2022 Express
# (مدعوم رسمياً على Server 2016 و Windows 10 1607+، نفس حد الحجم 10 جيجا) مع .NET Framework 4.8 الذي يحتاجه.
SQL2022_SSEI_URL = "https://download.microsoft.com/download/29654887-7cde-4397-bba3-d7f087970845/SQL2022-SSEI-Expr.exe"
NET48_URL = "https://download.visualstudio.microsoft.com/download/pr/014120d7-d689-4305-befd-3cb711108212/0fd66638cde16859462a6243a4629a50/ndp48-x86-x64-allos-enu.exe"
NET472_RELEASE = 461808                 # أقل رقم إصدار لـ .NET 4.7.2 (يحتاجه SQL Server 2022)
BUILD_1809 = 17763                      # Windows 10 1809 / Server 2019


def win_build():
    """رقم بناء ويندوز (14393 = Server 2016 / Win10 1607، 17763 = Server 2019 / 1809). 0 إن لم يكن ويندوز."""
    try:
        return int(sys.getwindowsversion().build) if is_windows() else 0
    except Exception:
        return 0


def sql_plan(build=None):
    """أي SQL Server يُثبَّت على هذا الجهاز: (الإصدار، رابط المُنزّل، يحتاج .NET 4.8؟)."""
    b = win_build() if build is None else build
    if b and b < BUILD_1809:
        return "2022", SQL2022_SSEI_URL, True
    return "2025", SQL_SSEI_URL, False
ODBC18_URL = "https://go.microsoft.com/fwlink/?linkid=2345415"
SQL_PORT = 1433
INSTANCE = "SQLEXPRESS"
DB_NAME = "ZKAttendancePro4"
JOIN_MAGIC = "AUREXNET1:"                 # رموز ما قبل 100.30.1 (scrypt n=2^15) — تُقرأ دائماً
JOIN_MAGIC2 = "AUREXNET2:"                # 100.30.1 (R3): أول بايت = log2(n) لـ scrypt، و PIN جديد 8 خانات على الأقل
JOIN_LOGN = 17
JOIN_MIN_PIN = 8
ONLINE_SEC = 180                      # جهاز يُعتبر متصلاً إن أرسل نبضة خلال آخر 3 دقائق

NET_MSSQL = ("IF OBJECT_ID('net_clients') IS NULL CREATE TABLE net_clients(host NVARCHAR(100) NOT NULL PRIMARY KEY, role NVARCHAR(10) NOT NULL DEFAULT '', "
             "usr NVARCHAR(60) NOT NULL DEFAULT '', version NVARCHAR(20) NOT NULL DEFAULT '', ip NVARCHAR(60) NOT NULL DEFAULT '', last_seen NVARCHAR(19) NOT NULL DEFAULT '', "
             "first_seen NVARCHAR(19) NOT NULL DEFAULT '')")
UPD_MSSQL = ("IF OBJECT_ID('net_update') IS NULL CREATE TABLE net_update(id INT NOT NULL PRIMARY KEY, version NVARCHAR(20) NOT NULL, sha256 NVARCHAR(64) NOT NULL, "
             "notes NVARCHAR(MAX) NOT NULL DEFAULT '', size INT NOT NULL DEFAULT 0, published NVARCHAR(19) NOT NULL DEFAULT '', forced INT NOT NULL DEFAULT 0, "
             "data VARBINARY(MAX) NULL, url NVARCHAR(1000) NOT NULL DEFAULT '', sig NVARCHAR(200) NOT NULL DEFAULT '')")
UPD_SQLITE = ("CREATE TABLE IF NOT EXISTS net_update(id INTEGER PRIMARY KEY, version TEXT NOT NULL, sha256 TEXT NOT NULL, notes TEXT NOT NULL DEFAULT '', "
              "size INTEGER NOT NULL DEFAULT 0, published TEXT NOT NULL DEFAULT '', forced INTEGER NOT NULL DEFAULT 0, data BLOB, "
              "url TEXT NOT NULL DEFAULT '', sig TEXT NOT NULL DEFAULT '')")
NET_SQLITE = ("CREATE TABLE IF NOT EXISTS net_clients(host TEXT PRIMARY KEY, role TEXT NOT NULL DEFAULT '', usr TEXT NOT NULL DEFAULT '', version TEXT NOT NULL DEFAULT '', "
              "ip TEXT NOT NULL DEFAULT '', last_seen TEXT NOT NULL DEFAULT '', first_seen TEXT NOT NULL DEFAULT '')")


# ------------------------------------------------------------------ الدور والإعداد المحلي
def read_conf(conn_file):
    try:
        return json.load(open(conn_file, encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def write_conf(conn_file, cfg):
    os.makedirs(os.path.dirname(conn_file), exist_ok=True)
    tmp = conn_file + ".tmp"
    open(tmp, "w", encoding="utf-8").write(json.dumps(cfg, ensure_ascii=False))
    os.replace(tmp, conn_file)


def role(conn_file):
    cfg = read_conf(conn_file)
    if cfg.get("kind") == "sqlite" or not cfg:
        return "single"
    r = cfg.get("role")
    if r in ROLES:
        return r
    sv = str(cfg.get("server", "")).lower()                 # قاعدة SQL Server أقدم بلا دور: محلية = رئيسي
    return "main" if sv.startswith((".", "(local)", "localhost", socket.gethostname().lower())) else "branch"


def set_role(conn_file, new_role):
    cfg = read_conf(conn_file); cfg["role"] = new_role; write_conf(conn_file, cfg)


def automation_allowed(conn_file):
    """الأعمال الآلية (سحب تلقائي، تيليجرام، خادم الجوال، النسخ المجدول) تعمل على المنفرد والرئيسي فقط."""
    return role(conn_file) != "branch"


def hostname():
    return socket.gethostname()


def lan_ips():
    """عناوين IPv4 لهذا الجهاز على الشبكة المحلية (بلا 127.x)."""
    out = []
    try:
        for info in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ip = info[4][0]
            if not ip.startswith("127.") and ip not in out:
                out.append(ip)
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); s.connect(("10.255.255.255", 1)); ip = s.getsockname()[0]; s.close()
        if not ip.startswith("127.") and ip not in out:
            out.insert(0, ip)
    except OSError:
        pass
    return out


def conf_port(conn_file):
    """100.20.0: منفذ SQL الحالي لهذا السيرفر (لو غيّرته من «حماية السيرفر»)."""
    cfg = read_conf(conn_file)
    _, p = _hostport(normalize_server(cfg.get("server", "")))
    try:
        return int(p or cfg.get("sql_port") or SQL_PORT)
    except (TypeError, ValueError):
        return SQL_PORT


def server_addresses(port=SQL_PORT):
    """عناوين يجرّبها الجهاز الفرعي بالترتيب: IP ثابت بالمنفذ، ثم اسم الجهاز بالمنفذ، ثم اسم النسخة (SQL Browser)."""
    host = hostname()
    return ["%s,%d" % (ip, port) for ip in lan_ips()] + ["%s,%d" % (host, port), "%s\\%s" % (host, INSTANCE)]


# ------------------------------------------------------------------ نبض الأجهزة المتصلة
def ensure_table(db):
    ms = db.kind == "mssql"
    db.x(NET_MSSQL if ms else NET_SQLITE)
    db.x(UPD_MSSQL if ms else UPD_SQLITE)
    try:                                                   # عمود «الفرع/الموقع» (100.10.1) لقواعد أقدم
        if ms:
            db.x("IF COL_LENGTH('net_clients','site') IS NULL ALTER TABLE net_clients ADD site NVARCHAR(60) NOT NULL DEFAULT ''")
        elif "site" not in [r["name"] for r in db.q("PRAGMA table_info(net_clients)")]:
            db.x("ALTER TABLE net_clients ADD COLUMN site TEXT NOT NULL DEFAULT ''")
    except Exception:
        pass
    try:                                                   # 100.29.2: توقيع التحديث المنشور للفروع (رابط + توقيع latest.json)
        if ms:
            db.x("IF COL_LENGTH('net_update','url') IS NULL ALTER TABLE net_update ADD url NVARCHAR(1000) NOT NULL DEFAULT ''")
            db.x("IF COL_LENGTH('net_update','sig') IS NULL ALTER TABLE net_update ADD sig NVARCHAR(200) NOT NULL DEFAULT ''")
        else:
            have = [r["name"] for r in db.q("PRAGMA table_info(net_update)")]
            for col in ("url", "sig"):
                if col not in have:
                    db.x("ALTER TABLE net_update ADD COLUMN %s TEXT NOT NULL DEFAULT ''" % col)
    except Exception:
        pass


def site_name(conn_file):
    """اسم الفرع/الموقع لهذا الجهاز (مثل «المقر الرئيسي» أو «فرع نابلس»)، يُحفظ محلياً."""
    return read_conf(conn_file).get("site", "")


def set_site(conn_file, name):
    cfg = read_conf(conn_file); cfg["site"] = (name or "").strip()[:60]; write_conf(conn_file, cfg)


def heartbeat(db, my_role, user, version, host=None, site=""):
    """يسجّل أن هذا الجهاز متصل الآن (كل دقيقة). يرجع True عند النجاح."""
    host = (host or hostname())[:100]; now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    ip = (lan_ips() or [""])[0]; site = (site or "")[:60]
    try:
        n = db.x("UPDATE net_clients SET role=?, usr=?, version=?, ip=?, last_seen=?, site=? WHERE host=?", (my_role, user or "", version or "", ip, now, site, host))
        if not n:
            db.x("INSERT INTO net_clients(host, role, usr, version, ip, last_seen, first_seen, site) VALUES(?,?,?,?,?,?,?,?)",
                 (host, my_role, user or "", version or "", ip, now, now, site))
        return True
    except Exception:
        return False


def clients(db, now=None):
    """الأجهزة التي اتصلت بالقاعدة، مع حالة «متصل الآن» (نبضة خلال آخر 3 دقائق)."""
    now = now or datetime.now()
    try:
        rows = db.q("SELECT host, role, usr, version, ip, last_seen, first_seen, site FROM net_clients ORDER BY last_seen DESC")
    except Exception:
        return []
    for r in rows:
        try:
            r["online"] = (now - datetime.strptime(str(r["last_seen"])[:19], "%Y-%m-%d %H:%M:%S")).total_seconds() <= ONLINE_SEC
        except ValueError:
            r["online"] = False
    return rows


def forget_client(db, host):
    db.x("DELETE FROM net_clients WHERE host=?", (host,))


# ------------------------------------------------------------------ تحديث كل الأجهزة من الرئيسي
def is_private(addr):
    """هل العنوان داخل الشبكة المحلية (10.x، 172.16-31.x، 192.168.x، اسم جهاز بلا نقاط)؟"""
    h = str(addr).split(",")[0].split("\\")[0].strip().lower()
    if h in (".", "(local)", "localhost") or ("." not in h and ":" not in h):
        return True
    parts = h.split(".")
    if len(parts) == 4 and all(x.isdigit() for x in parts):
        a, b = int(parts[0]), int(parts[1])
        return a == 10 or a == 127 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168) or (a == 100 and 64 <= b <= 127)
    return False


LEGACY_SLOT = 2                          # 100.15.1: نسخة Server 2016 تُنشر بجانب الحديثة (id=1) في net_update


def signed_manifest(version, sha256, url="", sig=""):
    """100.29.2: نفس حقول latest.json الموقّعة (protect.manifest_payload)."""
    return {"version": str(version or ""), "url": str(url or ""), "sha256": str(sha256 or "").lower(), "sig": str(sig or "")}


def is_signed(version, sha256, url="", sig=""):
    """هل التحديث المنشور موقّع بمفتاح التحديثات نفسه الذي يتحقق منه التحديث عبر الإنترنت؟"""
    from . import protect
    return bool(sig) and protect.verify_update(signed_manifest(version, sha256, url, sig))


def find_signed(sha256, docs):
    """يبحث في ملفات latest.json (الحديثة و«legacy») عن مدخل موقّع بنفس البصمة.
    يرجع نسخة من المدخل مع slot (1 = الحديثة، LEGACY_SLOT = نسخة Server 2016) أو None."""
    from . import protect
    sha = str(sha256 or "").lower()
    for d in docs:
        if not isinstance(d, dict):
            continue
        for m, slot in ((d, 1), (d.get("legacy"), LEGACY_SLOT)):
            if isinstance(m, dict) and str(m.get("sha256") or "").lower() == sha and protect.verify_update(m):
                return dict(m, slot=slot)
    return None


def publish_update(db, path, version, sha256, notes="", forced=False, slot=1, url="", sig=""):
    """الرئيسي يحفظ مثبّت النسخة الجديدة داخل القاعدة المشتركة، فتأخذه الأجهزة الفرعية منه مباشرة عبر الشبكة
    (لا تحتاج إنترنت). يتحقق من بصمة SHA-256 قبل الحفظ.
    100.29.2: يحفظ معه رابط وتوقيع latest.json؛ الأجهزة الفرعية ترفض أي مثبّت غير موقّع بمفتاح التحديثات."""
    data = open(path, "rb").read()
    if hashlib.sha256(data).hexdigest().lower() != (sha256 or "").lower():
        raise ValueError("بصمة ملف التحديث غير مطابقة — لن يُنشر")
    if not is_signed(version, sha256, url, sig):
        raise ValueError("ملف التحديث غير موقّع بمفتاح البرنامج — لن يُنشر للأجهزة الفرعية")
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db.x("DELETE FROM net_update WHERE id=?", (slot,))
    db.x("INSERT INTO net_update(id, version, sha256, notes, size, published, forced, data, url, sig) VALUES(?,?,?,?,?,?,?,?,?,?)",
         (slot, version, sha256.lower(), notes or "", len(data), now, 1 if forced else 0, data, url or "", sig or ""))
    return len(data)


def _slot(build=None):
    """أي نسخة تناسب هذا الجهاز: 1 = الحديثة، 2 = نسخة Server 2016 / Windows 10 قبل 1809."""
    b = win_build() if build is None else build
    return LEGACY_SLOT if (b and b < BUILD_1809) else 1


def update_info(db, build=None):
    """معلومات التحديث المنشور من الرئيسي والمناسب لنظام هذا الجهاز (بدون الملف نفسه)، أو None.
    100.29.2: يتضمّن signed=True/False (توقيع مفتاح التحديثات)."""
    try:
        r = db.one("SELECT version, sha256, notes, size, published, forced, url, sig FROM net_update WHERE id=?", (_slot(build),))
    except Exception:
        try:                                              # قاعدة لم تُرقَّ بعد (بلا عمودي url/sig) = غير موقّع
            r = db.one("SELECT version, sha256, notes, size, published, forced FROM net_update WHERE id=?", (_slot(build),))
        except Exception:
            return None
    if not r:
        return None
    r = dict(r)
    r["signed"] = is_signed(r.get("version"), r.get("sha256"), r.pop("url", ""), r.pop("sig", ""))
    return r


def set_forced(db, forced):
    db.x("UPDATE net_update SET forced=?", (1 if forced else 0,))


def fetch_update(db, dest_dir=None, build=None, newer_than=None):
    """الجهاز الفرعي يأخذ المثبّت المناسب لنظامه من القاعدة، يتحقق من توقيعه وبصمته، ويحفظه بملف مؤقت. يرجع المسار.
    100.29.2: وجود السجل بالقاعدة لا يكفي — يجب أن يحمل توقيع Ed25519 صحيحاً بمفتاح التحديثات (نفس فحص التحديث
    عبر الإنترنت)، وإلا يُرفض: من يملك الكتابة بالقاعدة لا يستطيع تشغيل برنامج على كل الأجهزة الفرعية."""
    try:
        r = db.one("SELECT version, sha256, data, url, sig FROM net_update WHERE id=?", (_slot(build),))
    except Exception:
        raise ValueError("التحديث المنشور غير موقّع بمفتاح البرنامج — رُفض لحمايتك. أعد النشر من الجهاز الرئيسي بعد تحديثه")
    if not r or not r["data"]:
        raise ValueError("لا يوجد تحديث منشور من الجهاز الرئيسي")
    if not is_signed(r["version"], r["sha256"], r["url"], r["sig"]):
        raise ValueError("التحديث المنشور غير موقّع بمفتاح البرنامج — رُفض لحمايتك. أعد النشر من الجهاز الرئيسي بعد تحديثه")
    if newer_than:                                    # 100.30.1: لا تخفيض — الصف قد يُبدَّل بنسخة موقّعة أقدم بين العرض والتنزيل
        from .selfupdate import is_newer
        if not is_newer(str(r["version"]), str(newer_than)):
            raise ValueError("التحديث المنشور ليس أحدث من نسختك (%s) — لن يُثبَّت" % newer_than)
    data = bytes(r["data"])
    sha = hashlib.sha256(data).hexdigest().lower()
    if sha != str(r["sha256"]).lower():
        raise ValueError("ملف التحديث تالف (البصمة غير مطابقة)")
    base = dest_dir or tempfile.gettempdir(); os.makedirs(base, exist_ok=True)
    folder = tempfile.mkdtemp(prefix="AUREX_upd_", dir=base)     # مجلد جديد خاص بهذا التنزيل (لا اسم متوقَّع)
    path = os.path.join(folder, "OZ_HR_Update_%s.exe" % re.sub(r"[^0-9A-Za-z._-]", "", str(r["version"])))
    with open(path, "wb") as f:
        f.write(data)
    try:
        from . import selfupdate
        selfupdate.expect(path, sha)
    except Exception:
        pass
    return path


def branch_needs_update(db, my_version):
    """يرجع معلومات التحديث إن كان الرئيسي نشر نسخة أحدث (وموقّعة) من نسخة هذا الجهاز."""
    from .selfupdate import is_newer
    info = update_info(db)
    return info if info and info.get("signed") and is_newer(info["version"], my_version) else None


# ------------------------------------------------------------------ رمز ربط الجهاز الفرعي
def _kdf(pin, salt, logn=15):
    if not 14 <= int(logn) <= 20:
        raise ValueError("رمز الربط تالف أو ناقص — انسخه كاملاً")
    return hashlib.scrypt(str(pin).encode("utf-8"), salt=salt, n=2 ** int(logn), r=8, p=1, dklen=32, maxmem=2 ** (int(logn) + 11))


def make_join_code(conn_file, master_key, pin, addresses=None, public=None):
    """رمز نصّي (يُنسخ أو يُحفظ كملف .aurexnet) يحمل عنوان السيرفر وحساب الاتصال ومفتاح البيانات، مشفّراً بالـ PIN."""
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    from . import crypto
    if len(str(pin or "")) < JOIN_MIN_PIN:
        raise ValueError("الرقم السري للربط %d خانات على الأقل" % JOIN_MIN_PIN)
    cfg = read_conf(conn_file)
    if cfg.get("kind") == "sqlite" or "cred" not in cfg:
        raise ValueError("هذا الجهاز ليس سيرفراً بعد — حوّله إلى «جهاز رئيسي» أولاً")
    cred = json.loads(crypto.unseal(crypto.subkey(master_key, "sqlpw"), cfg["cred"], b"conn"))
    servers = list(addresses or server_addresses(conf_port(conn_file)))
    for p in public or []:                                  # عنوان خارجي/VPN للفروع البعيدة — يُجرَّب بعد العناوين المحلية
        p = (p or "").strip()
        if p and p not in servers:
            servers.append(p if ("," in p or "\\" in p) else "%s,%d" % (p, SQL_PORT))
    payload = {"v": 1, "servers": servers, "database": cfg.get("database", DB_NAME), "login": cred["login"], "pwd": cred["pwd"],
               "key": base64.b64encode(master_key).decode(), "main": hostname(), "created": datetime.now().strftime("%Y-%m-%d %H:%M")}
    salt, nonce = os.urandom(16), os.urandom(12)
    aad = JOIN_MAGIC2.encode() + bytes([JOIN_LOGN])
    blob = AESGCM(_kdf(pin, salt, JOIN_LOGN)).encrypt(nonce, json.dumps(payload).encode("utf-8"), aad)
    return JOIN_MAGIC2 + base64.urlsafe_b64encode(bytes([JOIN_LOGN]) + salt + nonce + blob).decode()


def read_join_code(code, pin):
    """يفك رمز الربط. يرمي ValueError برسالة عربية عند رمز تالف أو رقم سري خاطئ."""
    from cryptography.exceptions import InvalidTag
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    code = "".join(str(code or "").split())
    v2 = code.startswith(JOIN_MAGIC2)
    if not v2 and not code.startswith(JOIN_MAGIC):
        raise ValueError("هذا ليس رمز ربط AUREX صالحاً")
    try:
        raw = base64.urlsafe_b64decode(code[len(JOIN_MAGIC2 if v2 else JOIN_MAGIC):].encode())
        if v2:                                              # 100.30.1: معاملات scrypt داخل الرمز
            logn, raw = raw[0], raw[1:]
            aad = JOIN_MAGIC2.encode() + bytes([logn])
        else:
            logn, aad = 15, JOIN_MAGIC.encode()
        salt, nonce, blob = raw[:16], raw[16:28], raw[28:]
        data = json.loads(AESGCM(_kdf(pin, salt, logn)).decrypt(nonce, blob, aad))
    except InvalidTag:
        raise ValueError("الرقم السري غير صحيح") from None
    except Exception:
        raise ValueError("رمز الربط تالف أو ناقص — انسخه كاملاً") from None
    data["master"] = base64.b64decode(data.pop("key"))
    return data


def _tds_packet(ptype, payload, pid=1):
    import struct
    return struct.pack(">BBHHBB", ptype, 0x01, len(payload) + 8, 0, pid & 0xFF, 0) + payload


def _tds_read(sock):
    """يقرأ رسالة TDS كاملة (حتى حزمة EOM). يرجع (النوع، البيانات)."""
    import struct
    out, ptype = b"", None
    while True:
        hdr = b""
        while len(hdr) < 8:
            c = sock.recv(8 - len(hdr))
            if not c:
                raise OSError("انقطع الاتصال")
            hdr += c
        ptype, status, length = struct.unpack(">BBH", hdr[:4])
        if length < 8 or length > 32768:
            raise OSError("رد TDS غير صالح")
        body = b""
        while len(body) < length - 8:
            c = sock.recv(length - 8 - len(body))
            if not c:
                raise OSError("انقطع الاتصال")
            body += c
        out += body
        if status & 0x01:
            return ptype, out


def sql_cert_fingerprint(host, port=SQL_PORT, timeout=3.0, sock_factory=None):
    """100.30.1 (F10، تمهيد): بصمة SHA-256 لشهادة TLS التي يقدّمها SQL Server، عبر مصافحة TLS داخل حزم PRELOGIN
    (TDS 7.x). لا تُستعمل للرفض بعد — تُحفظ عند الربط فقط تمهيداً لتثبيت الشهادة لاحقاً (TrustServerCertificate=no).
    يرجع النص السداسي أو "" عند أي فشل (لا يمنع الربط أبداً)."""
    import ssl
    try:
        sock = (sock_factory or (lambda: socket.create_connection((host, int(port or SQL_PORT)), timeout=timeout)))()
    except Exception:
        return ""
    try:
        sock.settimeout(timeout)
        # PRELOGIN: VERSION(0) + ENCRYPTION(1)=ON + TERMINATOR
        opts = bytes([0x00, 0x00, 0x0B, 0x00, 0x06, 0x01, 0x00, 0x11, 0x00, 0x01, 0xFF])
        sock.sendall(_tds_packet(0x12, opts + bytes([0x0F, 0x00, 0x00, 0x00, 0x00, 0x00]) + b"\x01"))
        _ptype, resp = _tds_read(sock)
        enc = None
        i = 0
        while i + 5 <= len(resp) and resp[i] != 0xFF:
            tok, off, ln = resp[i], int.from_bytes(resp[i + 1:i + 3], "big"), int.from_bytes(resp[i + 3:i + 5], "big")
            if tok == 0x01 and ln >= 1 and off < len(resp):
                enc = resp[off]
            i += 5
        if enc not in (0x01, 0x03):                         # الخادم لا يدعم التشفير = لا شهادة
            return ""
        ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE   # نقرأ البصمة فقط
        inb, outb = ssl.MemoryBIO(), ssl.MemoryBIO()
        tls = ctx.wrap_bio(inb, outb, server_side=False)
        for _ in range(20):
            try:
                tls.do_handshake()
                done = True
            except ssl.SSLWantReadError:
                done = False
            data = outb.read()
            if data:
                sock.sendall(_tds_packet(0x12, data))
            if done:
                break
            _ptype, chunk = _tds_read(sock)
            inb.write(chunk)
        der = tls.getpeercert(True)
        return hashlib.sha256(der).hexdigest() if der else ""
    except Exception:
        return ""
    finally:
        try:
            sock.close()
        except Exception:
            pass


def join_network(conn_file, key_file, data, local_pw, server=None, connect=None, progress=None, probe=None, cert_probe=None):
    """يربط هذا الجهاز كجهاز فرعي: يجرّب عناوين السيرفر حتى ينجح أحدها، ثم يحفظ الاتصال (مشفّراً) ومفتاح البيانات
    محمياً بكلمة سر محلية لهذا الجهاز. connect(server, database, login, pwd) يرجع Db (قابل للاستبدال بالاختبارات).
    يرجع (db, master_key, العنوان الذي نجح)."""
    from . import crypto, dbpass, sqlsrv
    bad = dbpass.check_strength(local_pw)
    if bad:
        raise ValueError(bad)
    connect_is_real = connect is None
    connect = connect or (lambda sv, d, l, p: sqlsrv.Db.mssql(sqlsrv.conn_string(sv, d, l, p)))
    server = normalize_server(server) if server else server
    tried, last = ([server] if server else []) + [normalize_server(s) for s in data["servers"] if normalize_server(s) != server], None
    report = []
    for sv in tried:
        if progress:
            progress(sv)
        host, port = _hostport(sv)
        if port and probe and not probe(host, port):              # 100.17.5: فحص سريع (3 ث) بدل انتظار 15 ث لكل عنوان مغلق
            report.append("%s — %s" % (sv, "لا يرد (الجهاز مطفأ، أو شبكة مختلفة، أو الجدار الناري يمنع المنفذ %s)" % port)); continue
        try:
            db = connect(sv, data["database"], data["login"], data["pwd"])
            db.one("SELECT 1 AS ok")
            break
        except Exception as e:
            last = e; report.append("%s — %s" % (sv, str(e)[:120]))
    else:
        if report:
            raise ConnectionError("تعذّر الوصول للسيرفر:\n" + "\n".join("• " + r for r in report) +
                                  "\n\nتأكد: الجهاز الرئيسي شغّال والبرنامج يعمل عليه، الجهازان على نفس الشبكة، شبكة ويندوز على الرئيسي «خاصة/Private»، "
                                  "واضغط على الرئيسي «فحص منفذ الشبكة 1433». العنوان اليدوي يُكتب بفاصلة: 192.168.1.10,1433")
        raise ConnectionError("تعذّر الوصول للسيرفر على أي عنوان (%s). تأكد أن الجهاز الرئيسي يعمل وعلى نفس الشبكة.\n%s" % ("، ".join(tried), str(last)[:200]))
    master = data["master"]
    blob = crypto.seal(crypto.subkey(master, "sqlpw"), json.dumps({"login": data["login"], "pwd": data["pwd"]}), b"conn")
    cfg = {"server": sv, "database": data["database"], "cred": blob, "role": "branch", "main": data.get("main", ""), "servers": data["servers"]}
    # 100.30.1 (F10): تسجيل بصمة شهادة SQL Server عند الربط (معلومة فقط — الاتصال ما زال TrustServerCertificate=yes)
    if cert_probe is None and connect_is_real:
        cert_probe = lambda h, p: sql_cert_fingerprint(h, p)
    if cert_probe:
        try:
            h, p = _hostport(sv)
            fp = cert_probe(h, p or SQL_PORT)
            if fp:
                cfg["sql_cert_fp"] = fp
        except Exception:
            pass
    write_conf(conn_file, cfg)
    dbpass.create(key_file, local_pw, master)
    return db, master, sv


# ------------------------------------------------------------------ نقل البيانات من القاعدة المحلية إلى SQL Server
def _tables(db):
    if db.kind == "mssql":
        return [r["TABLE_NAME"] for r in db.q("SELECT TABLE_NAME FROM INFORMATION_SCHEMA.TABLES WHERE TABLE_TYPE='BASE TABLE'")]
    return [r["name"] for r in db.q("SELECT name FROM sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'")]


def _columns(db, table):
    if db.kind == "mssql":
        return [r["COLUMN_NAME"] for r in db.q("SELECT COLUMN_NAME FROM INFORMATION_SCHEMA.COLUMNS WHERE TABLE_NAME=? ORDER BY ORDINAL_POSITION", (table,))]
    return [r["name"] for r in db.q("PRAGMA table_info(%s)" % table)]


ORDER = ("meta", "users", "departments", "shifts", "patterns", "employees", "devices", "holidays")


def migrate(src, dst, progress=None, batch=500):
    """100.40.0: النقل كله بمهلة SQL Server العادية (عملية طويلة مقصودة، حتى لو بلّشت من الواجهة)."""
    from . import sqlsrv
    with sqlsrv.slow():
        return _migrate(src, dst, progress, batch)


def _migrate(src, dst, progress=None, batch=500):
    """ينسخ كل جداول القاعدة المحلية (SQLite) كما هي إلى القاعدة الجديدة (عادة SQL Server) بنفس مفتاح التشفير،
    فالحقول المشفّرة تُنسخ بلا فك. الجداول بالهدف تُفرَّغ أولاً. يحافظ على أرقام id (IDENTITY_INSERT).
    progress(النص، النسبة 0..100). يرجع {الجدول: عدد الصفوف}."""
    from . import schema
    schema.create(dst); ensure_table(dst)
    if "punches_archive" in _tables(src):          # 100.39.1: الأرشيف جدول اختياري ما بينشئه schema — كان ينترك بالنقل بصمت
        from . import backup
        with dst.admin() as raw:
            cur = raw.cursor(); backup._ensure_optional(cur, dst.kind, "punches_archive"); raw.commit()
    have = set(_tables(dst))
    src_tables = [t for t in _tables(src) if t in have and t != "net_clients"]
    src_tables.sort(key=lambda t: (ORDER.index(t) if t in ORDER else len(ORDER), t))
    counts, total = {}, max(1, len(src_tables))
    ms = dst.kind == "mssql"
    if ms:
        for t in src_tables:
            dst.x("ALTER TABLE [%s] NOCHECK CONSTRAINT ALL" % t)
    try:
        for t in reversed(src_tables):
            dst.x("DELETE FROM [%s]" % t if ms else "DELETE FROM %s" % t)
        for i, t in enumerate(src_tables):
            if progress:
                progress("نقل جدول %s" % t, int(100 * i / total))
            cols = [c for c in _columns(src, t) if c in set(_columns(dst, t))]
            rows = src.q("SELECT %s FROM %s" % (",".join(cols), t))
            counts[t] = len(rows)
            if not rows:
                continue
            ident = ms and "id" in cols and bool((dst.one("SELECT COLUMNPROPERTY(OBJECT_ID(?), 'id', 'IsIdentity') AS i", (t,)) or {}).get("i"))
            sql = "INSERT INTO %s(%s) VALUES(%s)" % (("[%s]" % t) if ms else t, ",".join(("[%s]" % c) if ms else c for c in cols), ",".join("?" * len(cols)))
            data = [tuple(r[c] for c in cols) for r in rows]
            for k in range(0, len(data), batch):
                chunk = data[k:k + batch]
                if ident:
                    with dst.lock:                                   # IDENTITY_INSERT مرتبط بالجلسة: نفس الاتصال للأمر والإدخال
                        cur = dst.raw.cursor()
                        cur.execute("SET IDENTITY_INSERT [%s] ON" % t)
                        try:
                            cur.fast_executemany = True
                        except Exception:
                            pass
                        cur.executemany(sql, chunk)
                        cur.execute("SET IDENTITY_INSERT [%s] OFF" % t)
                        dst.raw.commit()
                else:
                    dst.many(sql, chunk)
    finally:
        if ms:
            for t in src_tables:
                try:
                    dst.x("ALTER TABLE [%s] WITH CHECK CHECK CONSTRAINT ALL" % t)
                except Exception:
                    dst.x("ALTER TABLE [%s] CHECK CONSTRAINT ALL" % t)
    if progress:
        progress("اكتمل النقل", 100)
    return counts


def verify_copy(src, dst, tables=None):
    """يقارن عدد الصفوف بين القاعدتين لكل جدول؛ يرجع قائمة الفروق [(جدول، المصدر، الهدف)]."""
    have = set(_tables(dst)); diff = []
    for t in tables or [t for t in _tables(src) if t in have and t != "net_clients"]:
        a = int((src.one("SELECT COUNT(*) AS c FROM %s" % t) or {"c": 0})["c"])
        b = int((dst.one("SELECT COUNT(*) AS c FROM %s" % t) or {"c": 0})["c"])
        if a != b:
            diff.append((t, a, b))
    return diff


def promote_to_main(conn_file, master_key, src_db, server=None, progress=None, admin_connstr=None, opener=None):
    """يحوّل جهازاً منفرداً (SQLite) إلى جهاز رئيسي: ينشئ قاعدة SQL Server وحساب اتصال، ينقل كل البيانات بنفس
    المفتاح، يتحقق من الأعداد، ثم يكتب conn.json الجديد بالدور «رئيسي». القاعدة المحلية القديمة تبقى كما هي (نسخة أمان)."""
    from . import sqlsrv
    server = server or ".\\" + INSTANCE
    old = read_conf(conn_file)
    tmp_conf = conn_file + ".new"
    if progress:
        progress("تجهيز قاعدة SQL Server", 2)
    sqlsrv.provision(server, DB_NAME, master_key, tmp_conf, admin_connstr)
    dst = (opener or sqlsrv.open_db)(tmp_conf, master_key)
    counts = migrate(src_db, dst, progress)
    diff = verify_copy(src_db, dst)
    if diff:
        raise RuntimeError("اختلاف بعدد الصفوف بعد النقل: %s" % "، ".join("%s %d≠%d" % d for d in diff))
    cfg = read_conf(tmp_conf); cfg["role"] = "main"; cfg["previous"] = old
    write_conf(conn_file, cfg); os.remove(tmp_conf)
    return dst, counts


# ------------------------------------------------------------------ تثبيت SQL Server 2025 Express (ويندوز)
def is_windows():
    return sys.platform.startswith("win")


def download(url, path, progress=None, chunk=1 << 16):
    """تنزيل ملف من رابط مايكروسوفت الرسمي مع تقدّم (البايتات المنزّلة، الحجم الكلي)."""
    import urllib.request
    req = urllib.request.Request(url, headers={"User-Agent": "AUREX-HR-PRO"})
    with urllib.request.urlopen(req, timeout=60) as r:
        total = int(r.headers.get("Content-Length") or 0); done = 0
        tmp = path + ".part"
        with open(tmp, "wb") as f:
            while True:
                b = r.read(chunk)
                if not b:
                    break
                f.write(b); done += len(b)
                if progress:
                    progress(done, total)
    os.replace(tmp, path)
    return path


# 100.30.1 (R8): مثبّتات مايكروسوفت (SQL Server / ODBC / .NET) تُنزَّل عبر HTTPS ثم تُشغَّل بصلاحية مدير — قبل تشغيلها
# نتحقق من توقيع Authenticode بأداة ويندوز نفسها: الحالة Valid والموقّع شركة Microsoft Corporation، وإلا يُحذف الملف ويُرفض.
_SIG_PS = ("$ErrorActionPreference='Stop'; [Console]::OutputEncoding=[Text.Encoding]::UTF8; "
           "$s = Get-AuthenticodeSignature -LiteralPath $env:AUREX_SIGPATH; "
           "$subj = ''; if ($s.SignerCertificate) { $subj = [string]$s.SignerCertificate.Subject }; "
           "Write-Output ('AUREXSIG|' + [string]$s.Status + '|' + $subj)")
_MS_SIGNER = re.compile(r"(?:^|,)\s*(?:CN|O)=\"?Microsoft Corporation\"?\s*(?:,|$)")


def _ps_run(cmd, env):
    import subprocess
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    r = subprocess.run(cmd, env=env, capture_output=True, timeout=120, creationflags=flags)
    out = (r.stdout or b"").decode("utf-8", "replace")
    if "AUREXSIG|" not in out:
        out += "\n" + (r.stderr or b"").decode("utf-8", "replace")
    return out


def _powershell_exe():
    """Windows PowerShell 5.1 بمساره الكامل (لا يُبحث في PATH فلا يُخدع بملف powershell.exe مزروع)."""
    root = os.environ.get("SystemRoot") or os.environ.get("windir") or r"C:\Windows"
    p = os.path.join(root, "System32", "WindowsPowerShell", "v1.0", "powershell.exe")
    return p if os.path.isfile(p) else "powershell.exe"


def verify_authenticode(path, runner=None):
    """يرجع (موثوق؟، الحالة، الموقّع). على غير ويندوز (بلا runner) يُتخطّى ويرجع (None, "skipped", "")."""
    if runner is None and not is_windows():
        return None, "skipped", ""
    env = dict(os.environ); env["AUREX_SIGPATH"] = os.path.abspath(path)
    # PowerShell 7 (pwsh) يضع مسارات وحداته في PSModulePath فيرثها powershell.exe 5.1 ويفشل تحميل Get-AuthenticodeSignature
    # («found in the module ... but the module could not be loaded») — نتركه يحسب مساره الافتراضي.
    for k in list(env):
        if k.upper() == "PSMODULEPATH":
            env.pop(k)
    try:
        out = (runner or _ps_run)([_powershell_exe(), "-NoProfile", "-NonInteractive", "-Command", _SIG_PS], env)
        out = (out or "").replace("\ufeff", "")
        line = next((l.strip() for l in reversed(out.splitlines()) if l.strip().startswith("AUREXSIG|")), "")
        if not line:
            # 100.30.1: لا مخرجات من أداة التوقيع (ملف فارغ أو تالف، أو خطأ في PowerShell) = غير موثوق
            err = " ".join(l.strip() for l in out.splitlines() if l.strip())
            return False, "unverified: %s" % (err[:120] or "no output"), ""
        _, status, subj = (line.split("|", 2) + ["", ""])[:3]
        status, subj = status.strip(), subj.strip()
    except Exception as e:
        return False, "error: %s" % str(e)[:120], ""
    return (status == "Valid" and bool(_MS_SIGNER.search(subj))), status, subj


def require_microsoft_signed(path, runner=None, what="الملف"):
    """يرفض (ويحذف) أي مثبّت غير موقّع توقيعاً صالحاً من مايكروسوفت. على غير ويندوز لا شيء يُشغَّل فيُتخطّى."""
    ok, status, subj = verify_authenticode(path, runner)
    if ok is None or ok:
        return True
    try:
        os.remove(path)
    except OSError:
        pass
    raise ValueError("%s الذي نُزّل ليس موقّعاً توقيعاً صالحاً من مايكروسوفت (الحالة: %s%s) — لم يُشغَّل لحمايتك. "
                     "قد يكون هناك وسيط على الشبكة يعدّل التنزيلات؛ جرّب شبكة أخرى." % (what, status or "—", ("، الموقّع: " + subj[:80]) if subj else ""))


def sysadmin_account():
    dom, usr = os.environ.get("USERDOMAIN", ""), os.environ.get("USERNAME", "")
    return ("%s\\%s" % (dom, usr)) if dom and usr else usr


def install_script(work, ssei, odbc_msi, sa_pwd, admin_account, status_file, port=SQL_PORT, with_sql=True, sql_ver="2025", net48=""):
    """سكربت PowerShell يُشغَّل بصلاحية مدير: تعريف ODBC 18، تنزيل حزمة SQL Server 2025 Express وتثبيتها بصمت
    (نسخة SQLEXPRESS، دخول SQL + ويندوز، TCP على منفذ ثابت)، فتح الجدار الناري، وتشغيل الخدمات.
    يكتب كل خطوة في status_file بصيغة «رقم|نص» حتى يعرضها البرنامج، والسطر الأخير «DONE|0» أو «FAIL|السبب»."""
    q = lambda s: str(s).replace("'", "''")
    lines = [
        "$ErrorActionPreference = 'Stop'",
        "$st = '%s'" % q(status_file),
        "function S($p, $t) { Add-Content -LiteralPath $st -Value ($p.ToString() + '|' + $t) -Encoding UTF8 }",
        "try {",
    ]
    if odbc_msi:
        lines += [
            "  S 5 'تثبيت تعريف الاتصال ODBC Driver 18'",
            "  $p = Start-Process msiexec.exe -ArgumentList '/i','\"%s\"','/quiet','/norestart','IACCEPTMSODBCSQLLICENSETERMS=YES' -Wait -PassThru" % q(odbc_msi),
            "  if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010 -and $p.ExitCode -ne 1638) { throw ('ODBC exit ' + $p.ExitCode) }",
        ]
    if with_sql and net48:
        lines += [
            "  $rel = (Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\NET Framework Setup\\NDP\\v4\\Full' -ErrorAction SilentlyContinue).Release",
            "  if (-not $rel -or $rel -lt %d) {" % NET472_RELEASE,
            "    S 10 'تثبيت .NET Framework 4.8 (يحتاجه SQL Server على هذا النظام)'",
            "    $p = Start-Process '%s' -ArgumentList '/q','/norestart' -Wait -PassThru" % q(net48),
            "    if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010 -and $p.ExitCode -ne 1641) { throw ('.NET 4.8 exit ' + $p.ExitCode) }",
            "  }",
        ]
    if with_sql:
        media = os.path.join(work, "media"); ext = os.path.join(work, "setup")
        lines += [
            "  S 15 'تنزيل حزمة SQL Server %s Express من مايكروسوفت (قد يستغرق دقائق)'" % sql_ver,
            "  $p = Start-Process '%s' -ArgumentList '/ACTION=Download','/MEDIAPATH=\"%s\"','/MEDIATYPE=Core','/QUIET' -Wait -PassThru" % (q(ssei), q(media)),
            "  $pkg = Get-ChildItem -LiteralPath '%s' -Filter 'SQLEXPR*.exe' -Recurse | Select-Object -First 1" % q(media),
            "  if (-not $pkg) { throw 'لم تُنزَّل حزمة التثبيت (تحقق من الإنترنت)' }",
            "  S 40 'فك حزمة التثبيت'",
            "  $p = Start-Process $pkg.FullName -ArgumentList '/q','/x:\"%s\"' -Wait -PassThru" % q(ext),
            "  S 50 'تثبيت SQL Server %s Express (5-15 دقيقة)'" % sql_ver,
            "  $sqlArgs = @('/Q','/ACTION=Install','/IACCEPTSQLSERVERLICENSETERMS','/FEATURES=SQLEngine','/INSTANCENAME=%s','/SECURITYMODE=SQL'," % INSTANCE,
            "    '/SAPWD=\"%s\"','/SQLSYSADMINACCOUNTS=\"%s\" \"BUILTIN\\Administrators\"','/TCPENABLED=1','/NPENABLED=0'," % (q(sa_pwd), q(admin_account)),
            ("    '/SQLSVCSTARTUPTYPE=Automatic','/BROWSERSVCSTARTUPTYPE=Automatic','/AZUREEXTENSIONENABLED=0','/UPDATEENABLED=0')" if sql_ver == "2025" else
             "    '/SQLSVCSTARTUPTYPE=Automatic','/BROWSERSVCSTARTUPTYPE=Automatic','/UPDATEENABLED=0','/SKIPRULES=RebootRequiredCheck')"),
            "  $p = Start-Process (Join-Path '%s' 'SETUP.EXE') -ArgumentList $sqlArgs -Wait -PassThru" % q(ext),
            "  if ($p.ExitCode -ne 0 -and $p.ExitCode -ne 3010) { throw ('SQL setup exit ' + $p.ExitCode + ' — راجع السجل: C:\\Program Files\\Microsoft SQL Server\\*\\Setup Bootstrap\\Log') }",
            "  S 85 'ضبط منفذ الشبكة %d'" % port,
            "  $inst = (Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Microsoft SQL Server\\Instance Names\\SQL').%s" % INSTANCE,
            "  $tcp = 'HKLM:\\SOFTWARE\\Microsoft\\Microsoft SQL Server\\' + $inst + '\\MSSQLServer\\SuperSocketNetLib\\Tcp'",
            "  Set-ItemProperty -Path $tcp -Name Enabled -Value 1",
            "  Set-ItemProperty -Path ($tcp + '\\IPAll') -Name TcpDynamicPorts -Value ''",
            "  Set-ItemProperty -Path ($tcp + '\\IPAll') -Name TcpPort -Value '%d'" % port,
            "  Restart-Service -Name 'MSSQL$%s' -Force" % INSTANCE,
            "  Set-Service -Name 'SQLBrowser' -StartupType Automatic; Start-Service -Name 'SQLBrowser' -ErrorAction SilentlyContinue",
        ]
    lines += [
        "  S 92 'فتح الجدار الناري للشبكة المحلية'",
        "  netsh advfirewall firewall delete rule name='AUREX HR PRO SQL' | Out-Null",
        "  netsh advfirewall firewall add rule name='AUREX HR PRO SQL' dir=in action=allow protocol=TCP localport=%d profile=private,domain | Out-Null" % port,
        "  netsh advfirewall firewall delete rule name='AUREX HR PRO SQL Browser' | Out-Null",
        "  netsh advfirewall firewall add rule name='AUREX HR PRO SQL Browser' dir=in action=allow protocol=UDP localport=1434 profile=private,domain | Out-Null",
        "  S 100 'DONE'",
        "  Add-Content -LiteralPath $st -Value 'DONE|0' -Encoding UTF8",
        "} catch {",
        "  Add-Content -LiteralPath $st -Value ('FAIL|' + $_.Exception.Message) -Encoding UTF8",
        "} finally {",
        # 100.29.2 (أمان): السكربت فيه كلمة سر sa (مدير SQL الكامل) نصاً صريحاً — يحذف نفسه بعد التنفيذ بدل أن يبقى بمجلد Temp
        "  if ($PSCommandPath) { Remove-Item -LiteralPath $PSCommandPath -Force -ErrorAction SilentlyContinue }",
        "}",
    ]
    return "\r\n".join(lines)


def run_elevated(ps1_path):
    """يشغّل سكربت PowerShell بصلاحية مدير (نافذة موافقة ويندوز UAC). يرجع True إن وافق المستخدم."""
    if not is_windows():
        raise OSError("تثبيت SQL Server متاح على ويندوز فقط")
    import ctypes
    params = '-NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%s"' % ps1_path
    rc = ctypes.windll.shell32.ShellExecuteW(None, "runas", "powershell.exe", params, None, 0)
    return int(rc) > 32


def read_status(status_file):
    """آخر حالة كتبها سكربت التثبيت: (النسبة، النص، انتهى؟، خطأ أو None)."""
    try:
        lines = [x.strip().lstrip("\ufeff") for x in open(status_file, encoding="utf-8-sig").read().splitlines() if x.strip()]
    except OSError:
        return 0, "بانتظار موافقة ويندوز…", False, None
    if not lines:
        return 0, "بدء التثبيت…", False, None
    head, _, text = lines[-1].partition("|")
    if head == "DONE":
        return 100, "اكتمل التثبيت", True, None
    if head == "FAIL":
        return 0, text, True, text or "فشل غير معروف"
    try:
        pct = int(head)
    except ValueError:
        pct = 0
    return pct, text, False, None


def sql_installed():
    """هل نسخة SQLEXPRESS مثبّتة على هذا الجهاز؟ (سجل ويندوز)."""
    if not is_windows():
        return False
    try:
        import winreg
        k = winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Microsoft SQL Server\Instance Names\SQL")
        winreg.QueryValueEx(k, INSTANCE)
        return True
    except OSError:
        return False


def odbc_ok():
    try:
        from . import sqlsrv
        return sqlsrv.pick_driver()
    except Exception:
        return ""


def prepare_install(with_sql=True, with_odbc=True, progress=None, work=None, sig_runner=None, fetch=None):
    """ينزّل ملفات مايكروسوفت الرسمية ويجهّز سكربت التثبيت. يرجع (مسار السكربت، ملف الحالة، كلمة سر sa)."""
    work = work or tempfile.mkdtemp(prefix="aurex_sql_")      # 100.29.2: مجلد جديد باسم عشوائي (لا اسماً متوقعاً قد يكون مُعدّاً مسبقاً)
    os.makedirs(work, exist_ok=True)
    ver, url, need_net = sql_plan()
    ssei = os.path.join(work, "SQL%s-SSEI-Expr.exe" % ver) if with_sql else ""
    msi = os.path.join(work, "msodbcsql18.msi") if with_odbc else ""
    net = os.path.join(work, "ndp48-x86-x64-allos-enu.exe") if (with_sql and need_net) else ""
    fetch = fetch or download
    if with_odbc:
        fetch(ODBC18_URL, msi, (lambda d, t: progress("تنزيل تعريف ODBC 18", d, t)) if progress else None)
        require_microsoft_signed(msi, sig_runner, "تعريف ODBC 18")
    if net:
        fetch(NET48_URL, net, (lambda d, t: progress("تنزيل .NET Framework 4.8", d, t)) if progress else None)
        require_microsoft_signed(net, sig_runner, ".NET Framework 4.8")
    if with_sql:
        fetch(url, ssei, (lambda d, t: progress("تنزيل مُثبّت SQL Server %s Express" % ver, d, t)) if progress else None)
        require_microsoft_signed(ssei, sig_runner, "مُثبّت SQL Server")
    sa = secrets.token_urlsafe(18) + "aA1!"
    status = os.path.join(work, "status.txt")
    ps1 = os.path.join(work, "install.ps1")
    open(ps1, "w", encoding="utf-8-sig").write(install_script(work, ssei, msi, sa, sysadmin_account(), status, with_sql=with_sql, sql_ver=ver, net48=net))
    return ps1, status, sa


def normalize_server(s):
    """100.17.5: «172.18.18.252:1433» (نقطتان كالمتصفح) ← «172.18.18.252,1433» كما يفهمه SQL Server؛ وتنظيف الفاصلة العربية والمسافات."""
    import re
    s = str(s or "").strip().replace("،", ",").replace(" ", "")
    m = re.fullmatch(r"([A-Za-z0-9.\-_]+):(\d{2,5})", s)
    return "%s,%s" % m.groups() if m else s


def _hostport(sv):
    host, _, port = str(sv).partition(",")
    return host.split("\\")[0], (int(port) if port.isdigit() else None)


def test_tcp(host, port=SQL_PORT, timeout=3):
    try:
        socket.create_connection((host, int(port)), timeout=timeout).close(); return True
    except OSError:
        return False


def check_servers(servers, probe=None, timeout=3):
    """100.17.7: فحص الاتصال قبل الربط — يرجع [(العنوان، يعمل؟)] لكل عنوان سيرفر."""
    probe = probe or (lambda h, p: test_tcp(h, p, timeout))
    out, seen = [], set()
    for sv in servers:
        sv = normalize_server(sv)
        if not sv or sv in seen:
            continue
        seen.add(sv); h, p = _hostport(sv)
        out.append((sv, bool(probe(h, p or SQL_PORT))))
    return out


def auto_publish(db, my_version, check=None, download=None, forced=False):
    """الجهاز الرئيسي: بعد تحديثه لنسخة جديدة، يجلب مثبّت نسخته نفسها من صفحة التحديثات وينشره للأجهزة الفرعية
    (مرة واحدة لكل نسخة). يرجع رقم النسخة المنشورة أو None."""
    from . import selfupdate
    from .selfupdate import is_newer
    info = update_info(db)
    if info and not is_newer(my_version, info["version"]):
        return None                                           # المنشور = نسختي أو أحدث
    raw = (check or selfupdate.check_raw)("0")
    if not raw or str(raw.get("version")) != str(my_version):
        return None                                           # لا نوزّع إلا نسخة الرئيسي نفسها
    # 100.15.1: ننشر النسختين (الحديثة + Server 2016) فيأخذ كل جهاز فرعي الأحدث المناسب لنظامه
    for slot, b in ((1, 30000), (LEGACY_SLOT, 14393)):
        pick = selfupdate.pick_build(raw, b)
        if pick and str(pick.get("version")) == str(my_version):
            path = (download or selfupdate.download)(pick)
            publish_update(db, path, pick["version"], pick["sha256"], raw.get("notes", ""), forced, slot, pick.get("url", ""), pick.get("sig", ""))
    return raw["version"]
