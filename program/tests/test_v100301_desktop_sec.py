"""100.30.1 — إصلاحات أمنية لبرنامج سطح المكتب (اختبارات تمنع رجوعها، كلها بلا شبكة).

1) F15: كلمة سر المايكروتك محلية (DPAPI) لا في القاعدة المشتركة + ترحيل القيمة القديمة + تثبيت شهادة الراوتر (TOFU).
2) R2: «تذكّرني» بشاشة الدخول غير مفعّلة افتراضياً، ومن فعّلها سابقاً تبقى له.
3) R3: رمز ربط ونسخة احتياطية جديدان بـ 8 خانات على الأقل و scrypt أقوى (المعاملات داخل الملف)، والقديم يفتح كما هو.
4) R4: سلسلة HMAC مفتاحية لسجل التدقيق، والأسطر القديمة لا تُعدّ كسراً، والفحص الصحي يكشف التعديل والحذف.
5) R8: مثبّتات مايكروسوفت لا تُشغَّل إلا بتوقيع Authenticode صالح من Microsoft Corporation.
6) تحديث الفروع: الملاحظات نص صريح، و«إلزامي» فقط لنسخة موقّعة أحدث فعلاً، ولا تخفيض عند التنزيل."""
import base64, gzip, hashlib, json, os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from cryptography.hazmat.primitives import serialization as _s
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from zkdesk import auditchain, backup, health, netsys, protect, schema, shield as SH, vault
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); return Repo(db, KEY)


@pytest.fixture
def fake_vault(monkeypatch):
    store = {}
    monkeypatch.setattr(vault, "supported", lambda: True)
    monkeypatch.setattr(vault, "remember", lambda n, t: store.__setitem__(n, t) or True)
    monkeypatch.setattr(vault, "recall", lambda n: store.get(n))
    monkeypatch.setattr(vault, "forget", lambda n: store.pop(n, None))
    return store


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


# ================================================================== 1) F15 المايكروتك
def test_mt_password_migrates_from_shared_db_to_local_vault(fake_vault):
    r = mk(); r.set_setting("mt_host", "192.168.88.1"); r.set_secret("mt_pass", "Router-Pass-9")
    assert SH.mt_migrate(r) is True
    assert fake_vault["mt_pass"] == "Router-Pass-9" and r.secret("mt_pass") == ""            # مُسحت من القاعدة المشتركة
    raw = r.db.one("SELECT v FROM meta WHERE k='sec_mt_pass'")["v"]
    assert raw == ""                                                                          # لا نص مشفّر باقٍ يقرؤه الفرع
    mt = SH.MikroTik.from_repo(r)
    assert mt.pw == "Router-Pass-9"                                                           # الجهاز الرئيسي يكمل بلا إعادة إدخال
    assert SH.mt_migrate(r) is False                                                          # مرة واحدة فقط


def test_mt_branch_does_not_get_password_and_save_goes_local(fake_vault, monkeypatch):
    r = mk(); r.set_setting("mt_host", "192.168.88.1")
    assert SH.set_mt_password(r, "New-Pass-1") is True
    assert r.secret("mt_pass") == "" and fake_vault["mt_pass"] == "New-Pass-1"
    # جهاز فرعي = حساب ويندوز/جهاز آخر: لا شيء في خزنته ولا شيء بالقاعدة
    other = {}
    monkeypatch.setattr(vault, "recall", lambda n: other.get(n))
    assert SH.MikroTik.from_repo(r).pw == ""


def test_mt_password_fallback_keeps_working_without_dpapi(monkeypatch):
    monkeypatch.setattr(vault, "supported", lambda: False)
    r = mk(); r.set_setting("mt_host", "10.0.0.1"); r.set_secret("mt_pass", "Old-Pass")
    assert SH.mt_migrate(r) is False and r.secret("mt_pass") == "Old-Pass"                    # لا فقدان لو DPAPI غير متاح
    assert SH.MikroTik.from_repo(r).pw == "Old-Pass"


class _Resp:
    def __init__(self, status, body):
        self.status, self.reason, self._b = status, "x", body

    def read(self):
        return self._b


class _Conn:
    def __init__(self, der, status=200, body=b'{"version": "7.15", "board-name": "hEX"}'):
        self.sock = type("S", (), {"getpeercert": lambda s, binary=False: der})()
        self.sent, self.status, self.body = [], status, body

    def request(self, method, path, body=None, headers=None):
        self.sent.append((method, path, dict(headers or {})))

    def getresponse(self):
        return _Resp(self.status, self.body)

    def close(self):
        pass


def test_mt_certificate_pinned_on_first_success_and_change_refused(fake_vault):
    conns = []

    def connect(der, status=200):
        def f(h, p, t):
            c = _Conn(der, status); conns.append(c); return c
        return f
    # فشل الدخول (401) لا يثبّت شيئاً
    with pytest.raises(ValueError):
        SH.MikroTik("192.168.88.1", "aurex-api", "pw", connect=connect(b"CERT-A", 401)).test()
    assert SH.mt_pin_info() is None
    # أول دخول ناجح يثبّت بصمة الشهادة
    assert SH.MikroTik("192.168.88.1", "aurex-api", "pw", connect=connect(b"CERT-A")).test()["version"] == "7.15"
    pin = SH.mt_pin_info()
    assert pin["fp"] == hashlib.sha256(b"CERT-A").hexdigest() and pin["host"] == "192.168.88.1" and pin["port"] == 443
    # شهادة مختلفة (راوتر منتحل/وسيط): رفض قبل إرسال كلمة السر
    with pytest.raises(SH.MikroTikPinError):
        SH.MikroTik("192.168.88.1", "aurex-api", "pw", connect=connect(b"CERT-EVIL")).test()
    assert conns[-1].sent == []                                                               # لم يُرسل أي طلب/Authorization
    # تغيير العنوان من القاعدة المشتركة (فرع يوجّه الرئيسي لجهازه) يُرفض أيضاً حتى بنفس الشهادة
    with pytest.raises(SH.MikroTikPinError):
        SH.MikroTik("192.168.1.66", "aurex-api", "pw", connect=connect(b"CERT-A")).test()
    assert conns[-1].sent == []
    # نفس الراوتر ونفس الشهادة: يعمل
    SH.MikroTik("192.168.88.1", "aurex-api", "pw", connect=connect(b"CERT-A")).test()
    assert conns[-1].sent and conns[-1].sent[0][2]["Authorization"].startswith("Basic ")
    # إعادة ضبط التثبيت من شاشة الإعدادات ← الشهادة الجديدة تُثبَّت
    SH.mt_pin_reset(); assert SH.mt_pin_info() is None
    SH.MikroTik("192.168.88.1", "aurex-api", "pw", connect=connect(b"CERT-B")).test()
    assert SH.mt_pin_info()["fp"] == hashlib.sha256(b"CERT-B").hexdigest()


def test_mt_no_certificate_means_no_password_sent(fake_vault):
    c = _Conn(None)
    with pytest.raises(SH.MikroTikPinError):
        SH.MikroTik("192.168.88.1", "u", "pw", connect=lambda h, p, t: c).test()
    assert c.sent == []


def test_mt_real_https_path_uses_pin_offline(fake_vault, monkeypatch):
    """المسار الحقيقي (بلا connect) يمر عبر _open — نستبدله فقط، والتحقق من البصمة يبقى في _req."""
    seen = []
    monkeypatch.setattr(SH.MikroTik, "_open", lambda self: seen.append(self.host) or _Conn(b"C1"))
    SH.MikroTik("10.1.1.1", "u", "pw").test()
    assert seen == ["10.1.1.1"] and SH.mt_pin_info()["fp"] == hashlib.sha256(b"C1").hexdigest()


def test_shield_settings_screen_saves_password_locally(fake_vault, tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    _app()
    from zkdesk.gui import shield_pages
    r = mk()
    page = type("P", (), {})()
    page.repo = r
    for n, val in (("mt_host", "192.168.88.1"), ("mt_user", "aurex-api"), ("mt_pass", "Typed-Pass-1")):
        setattr(page, n, type("W", (), {"text": (lambda s, v=val: v), "clear": lambda s: None})())
    page.mt_api = type("W", (), {"value": lambda s: 443})()
    _call_save_mt(shield_pages, page)
    assert fake_vault["mt_pass"] == "Typed-Pass-1" and r.secret("mt_pass") == ""


def _call_save_mt(mod, page):
    for v in vars(mod).values():
        if isinstance(v, type) and "_save_mt" in vars(v):
            return v._save_mt(page)
    raise AssertionError("no _save_mt")


# ================================================================== 2) R2 تذكّرني
def test_login_remember_off_by_default_but_kept_for_existing(tmp_path, monkeypatch, fake_vault):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    _app()
    from zkdesk.gui import app as gui
    r = mk()
    ld = gui.LoginDialog(r.db, False)
    assert ld.remember.isChecked() is False                                                   # جديد: غير مفعّلة
    fake_vault.update(login_user="admin", login_pass="pw-123456")
    ld2 = gui.LoginDialog(r.db, False)
    assert ld2.remember.isChecked() is True and ld2.u.text() == "admin"                       # من فعّلها سابقاً تبقى له


# ================================================================== 3) R3 أسرار أطول و scrypt أقوى للجديد فقط
def _legacy_backup(data, pw):
    salt, nonce = os.urandom(16), os.urandom(12)
    k = hashlib.scrypt(pw.encode(), salt=salt, n=2 ** 15, r=8, p=1, dklen=32, maxmem=2 ** 27)
    return b"ZKBK2" + salt + nonce + AESGCM(k).encrypt(nonce, gzip.compress(json.dumps(data).encode()), b"ZKBK2")


def test_backup_new_format_stronger_and_old_backups_still_open():
    blob = backup.seal({"v": 2, "tables": {}}, "long-enough-pw")
    assert blob[:5] == b"ZKBK3" and blob[5] == backup.LOGN_NEW >= 17
    assert backup.open_blob(blob, "long-enough-pw")["v"] == 2
    with pytest.raises(backup.BackupError):
        backup.open_blob(blob, "wrong-password")
    old = _legacy_backup({"v": 2, "tables": {}, "old": 1}, "1234")                             # نسخة قديمة بكلمة 4 أحرف
    assert backup.open_blob(old, "1234")["old"] == 1
    tampered = blob[:5] + bytes([15]) + blob[6:]                                              # خفض المعاملات يكسر الـ AAD
    with pytest.raises(backup.BackupError):
        backup.open_blob(tampered, "long-enough-pw")
    assert backup.pw_error("1234567") and not backup.pw_error("12345678")


def test_doctor_accepts_new_backup_format(tmp_path):
    from zkdoctor import checks
    p = tmp_path / "a.zkbak"; p.write_bytes(backup.seal({"v": 2, "tables": {}}, "long-enough-pw"))
    q = tmp_path / "b.zkbak"; q.write_bytes(_legacy_backup({"v": 2}, "1234"))
    assert checks.inspect_backup(str(p))[0] and checks.inspect_backup(str(q))[0]


def test_backup_password_dialog_requires_8(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    _app()
    from zkdesk.gui import app as gui
    shown = []
    monkeypatch.setattr(gui, "msg", lambda *a, **k: shown.append(a))
    d = gui.BackupPwDialog(); d.a.setText("123456"); d.b.setText("123456"); d.go()
    assert shown and d.result() == 0
    d2 = gui.BackupPwDialog(); d2.a.setText("12345678"); d2.b.setText("12345678"); d2.go()
    assert d2.result() == 1


def _main_conf(tmp_path):
    from zkdesk import crypto
    cf = str(tmp_path / "conn.json")
    netsys.write_conf(cf, {"kind": "mssql", "role": "main", "server": ".\\SQLEXPRESS", "database": "ZK",
                           "cred": crypto.seal(crypto.subkey(KEY, "sqlpw"), json.dumps({"login": "zkapp_1", "pwd": "S3cret!"}), b"conn")})
    return cf


def _legacy_join(payload, pin):
    salt, nonce = os.urandom(16), os.urandom(12)
    k = hashlib.scrypt(pin.encode(), salt=salt, n=2 ** 15, r=8, p=1, dklen=32, maxmem=2 ** 27)
    blob = AESGCM(k).encrypt(nonce, json.dumps(payload).encode(), b"AUREXNET1:")
    return "AUREXNET1:" + base64.urlsafe_b64encode(salt + nonce + blob).decode()


def test_join_code_new_needs_8_and_old_codes_still_open(tmp_path):
    cf = _main_conf(tmp_path)
    with pytest.raises(ValueError, match="8"):
        netsys.make_join_code(cf, KEY, "1234", ["10.0.0.1,1433"])
    code = netsys.make_join_code(cf, KEY, "12345678", ["10.0.0.1,1433"])
    assert code.startswith("AUREXNET2:")
    raw = base64.urlsafe_b64decode(code[len("AUREXNET2:"):])
    assert raw[0] == netsys.JOIN_LOGN >= 17
    assert netsys.read_join_code(code, "12345678")["master"] == KEY
    old = _legacy_join({"v": 1, "servers": ["10.0.0.1,1433"], "database": "ZK", "login": "l", "pwd": "p",
                        "key": base64.b64encode(KEY).decode(), "main": "M"}, "4321")
    assert netsys.read_join_code(old, "4321")["master"] == KEY                                  # رمز قديم بـ 4 خانات يعمل
    with pytest.raises(ValueError):
        netsys.read_join_code(old, "0000")


# ================================================================== 4) R4 سلسلة سجل التدقيق
def test_audit_chain_keyed_and_legacy_rows_tolerated():
    r = mk()
    r.db.insert("audit", {"ts": "2026-01-01 10:00:00", "usr": "old", "what": "سطر قديم قبل التحديث"})   # قديم بلا mac
    for i in range(5):
        r.audit("admin", "عملية %d" % i)
    rows = r.db.q("SELECT prev, mac FROM audit ORDER BY id")
    assert rows[0]["mac"] == "" and all(x["mac"] for x in rows[1:]) and rows[1]["prev"] == auditchain.GENESIS
    assert rows[2]["prev"] == rows[1]["mac"]
    res = r.audit_verify()
    assert res["ok"] and res["checked"] == 5 and res["legacy"] == 1 and res["unsigned"] == 0
    # المفتاح ليس ثابتاً معروفاً: قاعدة بمفتاح آخر لا تتحقق من نفس السلسلة
    assert auditchain.verify(r.db, key=auditchain.derive(b"\x01" * 32))["broken"]


def test_audit_chain_detects_edit_delete_and_forged_rows():
    r = mk()
    for i in range(6):
        r.audit("admin", "عملية %d" % i)
    ids = [x["id"] for x in r.db.q("SELECT id FROM audit ORDER BY id")]
    r.db.x("UPDATE audit SET what=? WHERE id=?", ("تعديل خبيث", ids[2]))
    res = r.audit_verify()
    assert not res["ok"] and res["broken"][0][0] == ids[2]
    it = [x for x in health.audit_chain_items(r.db)]
    assert it and it[0]["status"] == health.BAD
    # حذف سطر من الوسط
    r2 = mk()
    for i in range(6):
        r2.audit("admin", "عملية %d" % i)
    mid = r2.db.q("SELECT id FROM audit ORDER BY id")[3]["id"]
    r2.db.x("DELETE FROM audit WHERE id=?", (mid,))
    assert any("محذوف" in why for _, why in r2.audit_verify()["broken"])
    # سطر مزوّر بلا المفتاح (mac عشوائي)
    r3 = mk(); r3.audit("admin", "x")
    last = r3.db.one("SELECT mac FROM audit ORDER BY id DESC LIMIT 1")["mac"]
    r3.db.insert("audit", {"ts": "2026-12-13 10:00:00", "usr": "evil", "what": "منح صلاحيات", "prev": last, "mac": "0" * 64})
    assert not r3.audit_verify()["ok"]
    # سطر بلا توقيع بعد بدء السلسلة = تحذير منفصل (جهاز بنسخة أقدم أو إدخال مباشر)
    r4 = mk(); r4.audit("admin", "x"); r4.db.insert("audit", {"ts": "2026-12-13 10:00:00", "usr": "u", "what": "y"})
    res4 = r4.audit_verify()
    assert res4["ok"] and res4["unsigned"] == 1
    assert health.audit_chain_items(r4.db)[0]["status"] == health.WARN


def test_audit_chain_survives_window_and_trim(monkeypatch):
    r = mk()
    for i in range(12):
        auditchain.write(r.db, "a", str(i), "2020-01-%02d 10:00:00" % (i + 1))
    for i in range(4):
        r.audit("a", "new %d" % i)
    assert r.audit_verify(limit=5)["ok"]                                                      # نافذة جزئية: السابق خارجها موجود
    n = health.trim_audit(r.db, years=2)
    assert n == 12 and r.audit_verify()["ok"]                                                 # الأرشفة لا تُحسب حذفاً خبيثاً
    assert r.db.one("SELECT v FROM meta WHERE k=?", (auditchain.TRIM_KEY,))


def test_login_dialog_and_pwreset_audit_rows_are_signed(tmp_path, monkeypatch):
    from zkdesk import pwreset
    from datetime import datetime
    r = mk()
    pwreset._audit(r.db, "admin", "طلب استرجاع", datetime.now())
    assert r.db.one("SELECT mac FROM audit ORDER BY id DESC LIMIT 1")["mac"]
    assert r.audit_verify()["ok"]


def test_audit_list_never_loads_everything():
    r = mk()
    for i in range(20):
        r.audit("a", str(i))
    assert len(r.audit_list(-1)) <= 300 and len(r.audit_page(5, 5)) == 5
    assert r.audit_page(5, 5)[0]["what"] == "14" and r.audit_list(0) == []


def test_backup_does_not_carry_chain_columns():
    r = mk(); r.audit("a", "x")
    d = backup.dump(r, ["audit"])
    assert d["tables"]["audit"] and "mac" not in d["tables"]["audit"][0] and "prev" not in d["tables"]["audit"][0]


# ================================================================== 5) R8 توقيع مثبّتات مايكروسوفت
MS = "CN=Microsoft Corporation, O=Microsoft Corporation, L=Redmond, S=Washington, C=US"


def _runner(status, subject):
    calls = []

    def run(cmd, env):
        calls.append((cmd, env.get("AUREX_SIGPATH")))
        return "some banner\nAUREXSIG|%s|%s\n" % (status, subject)
    run.calls = calls
    return run


def test_authenticode_checks(tmp_path):
    f = tmp_path / "x.exe"; f.write_bytes(b"MZ")
    ok = _runner("Valid", MS)
    assert netsys.verify_authenticode(str(f), ok)[0] is True
    assert ok.calls[0][1] == str(f) and "Get-AuthenticodeSignature" in " ".join(ok.calls[0][0])
    assert netsys.verify_authenticode(str(f), _runner("NotSigned", ""))[0] is False
    assert netsys.verify_authenticode(str(f), _runner("HashMismatch", MS))[0] is False
    assert netsys.verify_authenticode(str(f), _runner("Valid", "CN=Evil Ltd, O=Evil"))[0] is False
    assert netsys.verify_authenticode(str(f), _runner("Valid", "CN=Not Microsoft Corporation Fake, O=X"))[0] is False

    def boom(cmd, env):
        raise OSError("powershell missing")
    assert netsys.verify_authenticode(str(f), boom)[0] is False                               # فشل التحقق = رفض
    # لا مخرجات (ملف فارغ يجعل PowerShell يرمي خطأ) أو خطأ نصي = رفض برسالة مفهومة لا «list index out of range»
    ok2, st, _ = netsys.verify_authenticode(str(f), lambda c, e: "")
    assert ok2 is False and st.startswith("unverified")
    ok3, st, _ = netsys.verify_authenticode(str(f), lambda c, e: "Get-AuthenticodeSignature : File is empty")
    assert ok3 is False and "File is empty" in st


def test_authenticode_drops_pwsh_module_path(tmp_path, monkeypatch):
    monkeypatch.setenv("PSModulePath", r"C:\Program Files\PowerShell\7\Modules")
    seen = {}

    def run(cmd, env):
        seen["env"] = env; seen["cmd"] = cmd
        return "AUREXSIG|NotSigned|"
    f = tmp_path / "x.exe"; f.write_bytes(b"MZ")
    netsys.verify_authenticode(str(f), run)
    assert not any(k.upper() == "PSMODULEPATH" for k in seen["env"]) and seen["cmd"][0].lower().endswith("powershell.exe")


@pytest.mark.skipif(os.name != "nt", reason="PowerShell حقيقي على ويندوز فقط")
def test_authenticode_real_powershell_unsigned(tmp_path):
    f = tmp_path / "x.exe"; f.write_bytes(b"MZ" + b"\0" * 512)
    ok, status, subj = netsys.verify_authenticode(str(f))
    assert ok is False and status in ("NotSigned", "UnknownError") and not status.startswith(("error", "unverified")), status


def test_authenticode_skipped_off_windows(tmp_path, monkeypatch):
    monkeypatch.setattr(netsys, "is_windows", lambda: False)
    f = tmp_path / "x.exe"; f.write_bytes(b"MZ")
    assert netsys.verify_authenticode(str(f))[0] is None and netsys.require_microsoft_signed(str(f))


def test_prepare_install_refuses_unsigned_installer_and_deletes_it(tmp_path):
    got = []

    def fetch(url, path, progress=None):
        open(path, "wb").write(b"MZ-fake"); got.append(path)
    with pytest.raises(ValueError, match="مايكروسوفت"):
        netsys.prepare_install(True, True, work=str(tmp_path / "w"), sig_runner=_runner("NotSigned", ""), fetch=fetch)
    assert got and not os.path.exists(got[0])                                                 # الملف المرفوض حُذف ولم يُشغَّل
    assert not os.path.exists(str(tmp_path / "w" / "install.ps1"))
    ps1, status, sa = netsys.prepare_install(True, True, work=str(tmp_path / "w2"), sig_runner=_runner("Valid", MS), fetch=fetch)
    assert os.path.exists(ps1)


# ================================================================== 6) تحديث الفروع: الحقول غير الموقّعة
@pytest.fixture
def upd_key(monkeypatch):
    k = Ed25519PrivateKey.generate()
    monkeypatch.setattr(protect, "UPDATE_PUB", base64.b64encode(k.public_key().public_bytes(_s.Encoding.Raw, _s.PublicFormat.Raw)).decode())
    return k


def _publish(r, tmp_path, k, version, forced=True, notes=""):
    p = tmp_path / ("u_%s.exe" % version); p.write_bytes(b"MZ" + os.urandom(2000))
    sha = hashlib.sha256(p.read_bytes()).hexdigest(); url = "https://example.invalid/%s.exe" % version
    sig = base64.b64encode(k.sign(protect.manifest_payload({"version": version, "url": url, "sha256": sha}))).decode()
    netsys.publish_update(r.db, str(p), version, sha, notes, forced, url=url, sig=sig)


def test_update_notes_are_plain_text(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    _app()
    from PySide6.QtWidgets import QLabel
    from zkdesk.gui import updateprompt
    evil = "<img src='http://evil.invalid/x.png'>، <a href='file:///C:/x'>اضغط</a>"
    d = updateprompt.UpdatePrompt(None, None, {"version": "<b>9</b>", "notes": evil}, "1.0")
    texts = [w.text() for w in d.findChildren(QLabel) if w.objectName() == "upnote"]
    assert texts and all("<img" not in t and "<a " not in t for t in texts)
    assert any("&lt;img" in t for t in texts)
    assert "<b>9</b>" not in " ".join(w.text() for w in d.findChildren(QLabel))
    assert updateprompt.plain("a\u202eb<") == "ab&lt;"


def test_forced_only_for_strictly_newer_signed_version(tmp_path, monkeypatch, upd_key):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    _app()
    from zkdesk.gui import updateprompt
    r = mk(); netsys.ensure_table(r.db)
    base = {"sha256": "0" * 64, "notes": "", "size": 1, "published": "", "forced": 1, "signed": True}
    same = updateprompt.NetUpdatePrompt(None, r, dict(base, version="100.30.1"), "100.30.1")
    older = updateprompt.NetUpdatePrompt(None, r, dict(base, version="100.20.0"), "100.30.1")
    assert same.forced is False and older.forced is False
    newer = updateprompt.NetUpdatePrompt(None, r, dict(base, version="100.31.0"), "100.30.1")
    assert newer.forced is True; newer.cd.stop()
    # بين عرض النافذة والتنزيل يبدّل أحدهم الصف بنسخة موقّعة أقدم: التنزيل يرفض (لا تخفيض)
    _publish(r, tmp_path, upd_key, "100.20.0")
    with pytest.raises(ValueError, match="ليس أحدث"):
        netsys.fetch_update(r.db, str(tmp_path / "dl"), newer_than="100.30.1")
    assert netsys.branch_needs_update(r.db, "100.30.1") is None
    _publish(r, tmp_path, upd_key, "100.31.0")
    assert netsys.fetch_update(r.db, str(tmp_path / "dl"), newer_than="100.30.1")


# ================================================================== 7أ) F10: بصمة شهادة SQL Server عند الربط (معلومة فقط)
def _fake_tds_server(cert, key, encrypt=0x01):
    """خادم TDS مصغّر محلي: يرد على PRELOGIN ثم يجري مصافحة TLS داخل حزم 0x12 كما يفعل SQL Server."""
    import socket, ssl, threading
    srv = socket.socket(); srv.bind(("127.0.0.1", 0)); srv.listen(1)
    ctx = ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER); ctx.load_cert_chain(cert, key)

    def run():
        c, _ = srv.accept(); c.settimeout(5)
        try:
            netsys._tds_read(c)
            opts = bytes([0x00, 0x00, 0x0B, 0x00, 0x06, 0x01, 0x00, 0x11, 0x00, 0x01, 0xFF]) + bytes(6) + bytes([encrypt])
            c.sendall(netsys._tds_packet(0x04, opts))
            if encrypt not in (1, 3):
                return
            inb, outb = ssl.MemoryBIO(), ssl.MemoryBIO()
            tls = ctx.wrap_bio(inb, outb, server_side=True)
            for _ in range(20):
                _t, data = netsys._tds_read(c); inb.write(data)
                try:
                    tls.do_handshake(); done = True
                except ssl.SSLWantReadError:
                    done = False
                out = outb.read()
                if out:
                    c.sendall(netsys._tds_packet(0x12, out))
                if done:
                    break
        except Exception:
            pass
        finally:
            c.close(); srv.close()
    threading.Thread(target=run, daemon=True).start()
    return srv.getsockname()[1]


def test_sql_cert_fingerprint_over_tds_prelogin(tmp_path):
    from zkdesk import mobile
    cp, kp, fp = mobile.ensure_cert(str(tmp_path))
    port = _fake_tds_server(cp, kp)
    assert netsys.sql_cert_fingerprint("127.0.0.1", port) == fp
    port2 = _fake_tds_server(cp, kp, encrypt=0x02)                                           # بلا تشفير = لا بصمة
    assert netsys.sql_cert_fingerprint("127.0.0.1", port2) == ""
    assert netsys.sql_cert_fingerprint("127.0.0.1", 1, timeout=0.5) == ""                    # فشل = "" ولا يرمي


def test_join_records_sql_cert_fingerprint(tmp_path):
    cf = _main_conf(tmp_path)
    data = netsys.read_join_code(netsys.make_join_code(cf, KEY, "12345678", ["10.0.0.1,1433"]), "12345678")
    bf, kf = str(tmp_path / "b" / "conn.json"), str(tmp_path / "b" / "dbkey.json")
    seen = []
    netsys.join_network(bf, kf, data, "Local-Pass-123", connect=lambda *a: Db.sqlite(),
                        cert_probe=lambda h, p: seen.append((h, p)) or "ab" * 32)
    assert seen == [("10.0.0.1", 1433)] and netsys.read_conf(bf)["sql_cert_fp"] == "ab" * 32
    bf2 = str(tmp_path / "c" / "conn.json")
    netsys.join_network(bf2, str(tmp_path / "c" / "k.json"), data, "Local-Pass-123", connect=lambda *a: Db.sqlite(),
                        cert_probe=lambda h, p: (_ for _ in ()).throw(OSError("x")))
    assert "sql_cert_fp" not in netsys.read_conf(bf2)                                         # الفشل لا يمنع الربط
