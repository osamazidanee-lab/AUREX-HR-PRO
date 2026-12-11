"""اختبارات مدير التراخيص (سطح المكتب): البوت (API مُحاكى)، البريد، الواجهة بدون شاشة."""
import os, sys, tempfile, smtplib
from unittest import mock
os.environ["ZKM_DATA_DIR"] = tempfile.mkdtemp()
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkapp import licformat as lf
from zkmanager import mail_bot as mb, mailer, store, telegram_bot as tb

PW = "Owner-Pass-12345"
MID = "A1B2-C3D4-E5F6"


@pytest.fixture(scope="module")
def vault():
    v = store.Vault(); v.create(PW); return v


def fake_factory(sent):
    def f(token):
        def call(method, **p):
            if method == "getMe":
                if token != "good": raise tb.TgError("Unauthorized")
                return {"username": "OsamaZidanIT_bot"}
            sent.append((method, p)); return [] if method == "getUpdates" else {}
        return call
    return f


def msg(bot, chat, text, typ="private"):
    bot.handle({"update_id": 1, "message": {"chat": {"id": chat, "type": typ}, "text": text, "from": {"first_name": "Ali", "username": "ali"}}})


def texts(sent, chat):
    return [p["text"] for m, p in sent if m == "sendMessage" and p["chat_id"] == chat]


def test_codes_roundtrip(vault):
    c = vault.issue(None, "شركة", MID, None, list(lf.FKEYS), 10, 2, email="a@b.c")
    body = lf.codes_email_body(c["customer"], c["mid"], c["exp"], c["activation"])
    pub = vault.priv.public_key()
    assert "[ZK-DB]" not in body
    info = lf.parse_activation(lf.extract_code(body, lf.TAG_ACT), pub, MID)
    assert info["max_emp"] == 10
    with pytest.raises(lf.LicError):
        lf.parse_activation(body, pub, "0000-0000-0000")      # جهاز آخر
    c2 = vault.issue(None, "شركة", MID, None, list(lf.FKEYS), 10, 2)
    assert c2["serial"] != c["serial"] and c2["activation"] != c["activation"]      # كل إصدار له رقم تسلسلي جديد


def test_build_config_has_key_and_bot(vault):
    vault.save_settings("me@x.com", {}); vault.save_tg(bot="OsamaZidanIT_bot")
    import json
    cfg = json.load(open(store.BUILDCFG, encoding="utf-8"))
    assert cfg["public_key"] == vault.public_text() and cfg["owner_email"] == "me@x.com" and cfg["telegram_bot"] == "OsamaZidanIT_bot"


def test_bot_flow(vault):
    sent = []; bot = tb.Bot(vault, fake_factory(sent)); bot.api = fake_factory(sent)("good")
    vault.save_tg(owner=0, bind="abc12345", mode="ask", months=12, preset="full")
    msg(bot, 111, "/owner WRONG"); assert vault.tg()["owner"] == 0
    msg(bot, 111, "/owner abc12345"); assert vault.tg()["owner"] == 111
    M2 = "0102-0304-0506"
    msg(bot, 222, "/start 010203040506"); msg(bot, 222, "شركة النور")
    assert any(m == "sendMessage" and p["chat_id"] == 111 and "reply_markup" in p for m, p in sent)
    bot.handle({"update_id": 2, "callback_query": {"id": "x", "data": "ok:010203040506", "message": {"chat": {"id": 999}}}})
    assert M2 in bot.pending                                              # غير المالك لا يوافق
    bot.handle({"update_id": 3, "callback_query": {"id": "y", "data": "ok:010203040506", "message": {"chat": {"id": 111}}}})
    assert M2 not in bot.pending and any(c["mid"] == M2 for c in vault.customers())
    body = "\n".join(texts(sent, 222)); assert "[ZK-ACT]" in body and "[ZK-DB]" not in body
    pub = vault.priv.public_key(); lf.parse_activation(lf.extract_code(body, lf.TAG_ACT), pub, M2)
    n = len(texts(sent, 222)); msg(bot, 222, "/start 010203040506")      # لا يُعاد إرسال الكود القديم: طلب جديد يحتاج موافقة المالك
    assert "[ZK-ACT]" not in "\n".join(texts(sent, 222)[n:])
    msg(bot, 333, "/start 0A0B0C0D0E0F"); msg(bot, 333, "مؤسسة")
    bot.handle({"update_id": 4, "callback_query": {"id": "z", "data": "no:0A0B0C0D0E0F", "message": {"chat": {"id": 111}}}})
    assert not any(c["mid"] == "0A0B-0C0D-0E0F" for c in vault.customers())
    msg(bot, 444, "/start ZZZ"); assert any("غير صحيح" in t for t in texts(sent, 444))
    msg(bot, 555, "/start 010203040506", typ="group"); assert not texts(sent, 555)
    for i in range(8): msg(bot, 666, "/start 0011223344%02X" % i)
    assert any("كثيرة" in t for t in texts(sent, 666))


def test_bot_never_auto_issues(vault):
    """حتى لو بقي mode=auto في إعدادات قديمة: لا يصدر البوت شيئاً بدون موافقة المالك."""
    sent = []; bot = tb.Bot(vault, fake_factory(sent)); bot.api = fake_factory(sent)("good")
    vault.save_tg(mode="auto", months=6, preset="basic")
    msg(bot, 777, "/start 99AABBCCDDEE"); msg(bot, 777, "متجر")
    assert not [x for x in vault.customers() if x["mid"] == "99AA-BBCC-DDEE"]
    assert "[ZK-ACT]" not in "\n".join(texts(sent, 777))
    vault.save_tg(mode="ask", months=12, preset="full")


def test_mail_send(vault):
    sent = []
    class S:
        def __init__(s, *a, **k): pass
        def login(s, u, p): sent.append(("login", u, p))
        def send_message(s, m): sent.append(("msg", m))
        def quit(s): pass
        def __enter__(s): return s
        def __exit__(s, *a): pass
    with mock.patch.object(smtplib, "SMTP_SSL", S):
        mailer.send({"host": "h", "port": 465, "security": "ssl", "user": "u@x.com", "password": "pw", "from_name": "O"}, "to@x.com", "موضوع", "نص")
    assert sent[0] == ("login", "u@x.com", "pw") and sent[1][0] == "msg"


class FakeImap:
    """محاكاة IMAP4_SSL بالحد الأدنى: صندوق واحد (INBOX)، كل رسالة (raw, seen)."""
    def __init__(self, msgs):
        self.msgs = msgs                            # dict: num(str) -> [raw_bytes, seen_bool]
        self.folder = "INBOX"

    def select(self, folder, readonly=False):
        self.folder = folder; return ("OK", [b"1"])

    def search(self, charset, what):
        assert what == "UNSEEN"
        nums = [n.encode() for n, (raw, seen) in self.msgs.items() if not seen]
        return ("OK", [b" ".join(nums)])

    def fetch(self, num, what):
        n = num.decode() if isinstance(num, bytes) else num
        raw, seen = self.msgs[n]
        return ("OK", [(None, raw)])

    def store(self, num, flag, val):
        n = num.decode() if isinstance(num, bytes) else num
        self.msgs[n][1] = True
        return ("OK", [b""])

    def logout(self):
        pass


def fake_imap_factory(fake):
    def connect_factory(cfg):
        def connect():
            return fake
        return connect
    return connect_factory


def _raw(frm, subject, body):
    return ("From: %s\r\nSubject: %s\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n%s" % (frm, subject, body)).encode("utf-8")


def test_mail_bot_flow(vault):
    vault.save_settings(vault.settings().get("owner_email", "o@x.com"), {"host": "smtp.x.com", "port": 465, "security": "ssl", "user": "o@x.com", "password": "pw", "from_name": "O"})
    vault.save_imap(host="imap.x.com", port=993, folder="INBOX", enabled=True)
    req = lf.build_request("شركة النور", "059", "c@x.com", "A1B1-C1D1-E1F1")
    other = "مرحباً، سؤال عادي لا علاقة له بالتفعيل."
    fake = FakeImap({"1": [_raw("c@x.com", "طلب تفعيل", req), False], "2": [_raw("friend@x.com", "أهلاً", other), False]})
    bot = mb.MailBot(vault, fake_imap_factory(fake))
    assert bot.ready()
    bot._poll_once()
    assert "A1B1-C1D1-E1F1" in bot.pending and bot.pending["A1B1-C1D1-E1F1"]["customer"] == "شركة النور"
    assert bot.pending["A1B1-C1D1-E1F1"]["email"] == "c@x.com"
    assert fake.msgs["1"][1] is True and fake.msgs["2"][1] is False      # الرسالة العادية لم تُلمس (تبقى غير مقروءة)
    sent = []
    class S:
        def __init__(s, *a, **k): pass
        def login(s, u, p): pass
        def send_message(s, m): sent.append(m)
        def quit(s): pass
        def __enter__(s): return s
        def __exit__(s, *a): pass
    with mock.patch.object(smtplib, "SMTP_SSL", S):
        cust = bot.approve("A1B1-C1D1-E1F1")
    assert cust["customer"] == "شركة النور" and "A1B1-C1D1-E1F1" not in bot.pending
    assert any(c["mid"] == "A1B1-C1D1-E1F1" for c in vault.customers())
    assert len(sent) == 1


def test_mail_bot_reject_and_verify(vault):
    fake = FakeImap({})
    bot = mb.MailBot(vault, fake_imap_factory(fake))
    assert bot.verify({"host": "h", "port": 993, "folder": "INBOX", "user": "u", "password": "p"})
    vault.save_imap(host="", enabled=False)
    assert not bot.ready() and not bot.start()


def test_gui_smoke(vault):
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from zkmanager import gui
    qa = QApplication.instance() or QApplication([])
    gui.store_v = vault; gui.BOT = tb.Bot(vault, fake_factory([])); gui.MAILBOT = mb.MailBot(vault, fake_imap_factory(FakeImap({})))
    w = gui.MainWindow()
    assert set(w.pages) == {"home", "new", "customers", "tg", "mail", "sql", "revoke", "settings", "guide"}
    for k in w.pages:
        w.open(k)
    w.open("home"); assert w.home.cards[0].big.text() == str(len(vault.customers())) and "KEY-" in w.home.sub.text()
    w.open("guide"); assert w.gd.tb.toPlainText().strip() and ":" in w.clock.t.text()
    f = w.form
    f.paste.setPlainText(lf.build_request("عميل واجهة", "059", "c@x.com", "1111-2222-3333")); f.read_request()
    assert f.mid.text() == "1111-2222-3333" and f.customer.text() == "عميل واجهة"
    c = vault.issue(None, f.customer.text(), f.mid.text(), f.expiry(), [k for k, cb in f.feats.items() if cb.isChecked()], 65535, 255, email=f.email.text())
    w.open("customers"); assert any(r["customer"] == "عميل واجهة" for r in w.cust.rows)
    w.cust.q.setText("واجهة"); assert len(w.cust.rows) == 1
    w.form.load(c); assert w.form.mid.isReadOnly() and w.form.max_emp.value() == 0
    dlg = gui.CodesDialog(c); assert c["activation"] in dlg.body()


def test_telegram_paste_robust_and_keyid():
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey as K
    k, k2 = K.generate(), K.generate()
    pub, mid = k.public_key(), "B43C-6AA1-8763"
    a = lf.make_activation(k, mid, None, ["hr"], 0, 0, "Test")
    body = lf.codes_email_body("x", mid, None, a, lf.pub_key_id(pub))
    for noise in ("", "‏", "​", "﻿"):
        t = body.replace("\n", "\n" + noise)
        assert lf.parse_activation(t, pub, mid)["mid"] == mid
    assert lf.parse_activation("[ZK-ACT] " + a + "\nThanks Osama", pub, mid)["mid"] == mid
    assert lf.parse_activation("`" + a.lower() + "`", pub, mid)["mid"] == mid
    import pytest
    with pytest.raises(lf.LicError) as e:
        lf.parse_activation(body, k2.public_key(), mid)
    assert "مفتاح" in str(e.value) and "KEY-" in str(e.value)


def test_vault_file_is_the_base(tmp_path, monkeypatch):
    """.zkvault تلقائي بعد كل تغيير؛ النقل لجهاز جديد = استرجاع الملف بنفس المفتاح والعملاء؛ ولا مفتاح جديد بصمت."""
    import importlib
    monkeypatch.setenv("ZKM_BACKUP_DIR", str(tmp_path / "bk"))
    assert store.list_backups() == [] and store.backup_age_days() is None
    v = store.Vault(); monkeypatch.setattr(store, "META", str(tmp_path / "m.json")); monkeypatch.setattr(store, "KEYFILE", str(tmp_path / "k.enc"))
    monkeypatch.setattr(store, "REGFILE", str(tmp_path / "r.enc")); monkeypatch.setattr(store, "PUBFILE", str(tmp_path / "p.txt"))
    v.create(PW)
    c = v.issue(None, "عميل نقل", MID, None, list(lf.FKEYS), 5, 1)
    bks = store.list_backups(); assert len(bks) >= 2 and store.backup_age_days() < 0.01
    pub = v.public_text(); act = c["activation"]
    # جهاز جديد: مجلد بيانات فارغ، فيه نسخ سابقة -> رفض إنشاء مفتاح جديد
    for n in ("META", "KEYFILE", "REGFILE", "PUBFILE"):
        os.remove(getattr(store, n))
    import pytest
    with pytest.raises(store.BackupsExist):
        store.Vault().create(PW)
    v2 = store.Vault(); v2.import_backup(open(bks[0][3], "rb").read(), PW)
    assert v2.public_text() == pub and [x["customer"] for x in v2.customers()] == ["عميل نقل"]
    lf.parse_activation(act, v2.priv.public_key(), MID)                  # نفس المفتاح: الأكواد القديمة ما زالت صالحة
    with pytest.raises(store.BadPassword):
        store.Vault().import_backup(open(bks[0][3], "rb").read(), "wrong-password-xx")
    for i in range(25):
        v2.auto_backup()
    assert len(store.list_backups()) == 20


def test_expiry_alerts_to_owner(vault):
    from datetime import date, timedelta
    sent = []; bot = tb.Bot(vault, fake_factory(sent)); bot.api = fake_factory(sent)("good")
    vault.save_tg(owner=777)
    vault.issue(None, "عميل قريب", "AAAA-BBBB-CCCC", date.today() + timedelta(days=5), ["hr"], 10, 1)
    vault.issue(None, "عميل بعيد", "AAAA-BBBB-DDDD", date.today() + timedelta(days=200), ["hr"], 10, 1)
    n0 = len(texts(sent, 777)); assert bot.expiry_alerts() >= 1
    t = "\n".join(texts(sent, 777)[n0:]); assert "عميل قريب" in t and "عميل بعيد" not in t and "5 يوم" in t
    assert bot.expiry_alerts() == 0                                                  # لا تكرار لنفس المرحلة
    assert bot.expiry_alerts(date.today() + timedelta(days=6)) == 1                  # بعد الانتهاء: مرحلة جديدة


def test_owner_file_makes_same_key_every_install(tmp_path):
    """نفس ملف المفتاح + أي كلمة سر = نفس المفتاح العام (لا يتغيّر بإعادة التثبيت)."""
    import json, base64, os
    from cryptography.hazmat.primitives.kdf.scrypt import Scrypt
    from cryptography.hazmat.primitives.ciphers.aead import AESGCM
    seed = os.urandom(32); salt = os.urandom(16); n = os.urandom(12)
    key = Scrypt(salt=salt, length=32, n=2 ** 15, r=8, p=1).derive(b"ABCDE-12345"); blob = n + AESGCM(key).encrypt(n, seed, b"zkowner-v1")
    f = tmp_path / "k.zkowner"; f.write_text(json.dumps({"v": 1, "salt": base64.b64encode(salt).decode(), "blob": base64.b64encode(blob).decode()}))
    got = store.read_owner_file(str(f), " abcde-12345 "); assert got == seed
    with pytest.raises(store.BadPassword):
        store.read_owner_file(str(f), "WRONG")


def test_replace_key_matches_program(vault, monkeypatch):
    """مدير بمفتاح قديم يستورد مفتاح المالك فيصير مطابقاً لمفتاح البرنامج، والأكواد الجديدة تُقبل في البرنامج."""
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from cryptography.hazmat.primitives import serialization as S
    from zkmanager import expected_key
    seed = os.urandom(32); k = Ed25519PrivateKey.from_private_bytes(seed)
    monkeypatch.setattr(expected_key, "EXPECTED_PUB", lf.b32(k.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)))
    assert not vault.matches_program()
    vault.replace_key(seed); assert vault.matches_program() and vault.key_id().startswith("KEY-")
    from datetime import date, timedelta
    c = vault.issue(None, "عميل", "AAAA-BBBB-CCCC", date.today() + timedelta(days=30), ["hr"], 10, 1)
    assert lf.parse_activation(c["activation"], k.public_key(), "AAAA-BBBB-CCCC")["max_emp"] == 10


# ------------------------------------------------------------------ 6.1.0
def test_sqlcode_verifies_in_program_format(vault):
    import datetime as _dt
    code = vault.sqlcode_for("1111-2222-3333")
    assert code.startswith("[ZK-SQL]") and lf.key_id(vault.public_text()) in code
    assert lf.verify_sqlcode(code, vault.priv.public_key(), "1111-2222-3333") == _dt.date.today() + _dt.timedelta(days=1)


def test_revoke_and_signed_doc(vault):
    import base64
    c = vault.issue(None, "عميل ملغى", "1111-2222-3333", None, ["hr"], 0, 0)
    vault.issue(c["id"], "عميل ملغى", "1111-2222-3333", None, ["hr"], 0, 0)          # تجديد = رقم تسلسلي ثاني
    ss = vault.revoke(c["id"], True)
    assert len(ss) == 2 and set(ss) <= set(vault.revoked()) and vault.reg["revoked_dirty"]
    d = vault.revoked_doc()
    vault.priv.public_key().verify(base64.b64decode(d["sig"]), lf.revoked_payload(d["serials"], d["ts"]))
    vault.revoke(c["id"], False); assert not vault.revoked()


def test_publish_revoked_via_github_api(vault):
    import json
    calls = []

    class R:
        def __init__(s, b): s.b = b
        def __enter__(s): return s
        def __exit__(s, *a): return False
        def read(s): return s.b
    def opener(req, timeout=0):
        calls.append((req.get_method(), req.full_url, req.data))
        return R(json.dumps({"sha": "abc"}).encode()) if req.get_method() == "GET" else R(b"{}")
    with pytest.raises(lf.LicError):
        vault.publish_revoked(opener)
    vault.save_gh(token="github_pat_x")
    c = vault.issue(None, "س", "1111-2222-3333", None, ["hr"], 0, 0); vault.revoke(c["id"], True)
    assert vault.publish_revoked(opener) == 1 and not vault.reg["revoked_dirty"]
    put = [x for x in calls if x[0] == "PUT"][0]
    assert put[1].endswith("/AUREX-HR-PRO-Releases/contents/revoked.json") and json.loads(put[2])["sha"] == "abc"


def test_bot_sql_flow(vault):
    sent = []
    bot = tb.Bot(vault, fake_factory(sent)); bot.api = fake_factory(sent)("good")
    vault.save_tg(owner=999)
    msg(bot, 55, "/start sql111122223333")
    assert "1111-2222-3333" in bot.sql_pending
    bot.handle({"callback_query": {"id": "1", "data": "sok:111122223333", "message": {"chat": {"id": 999}}}})
    assert any("[ZK-SQL]" in t for t in texts(sent, 55)) and not bot.sql_pending


def test_updater_accepts_only_signed(monkeypatch):
    import base64, hashlib, json
    from cryptography.hazmat.primitives import serialization as S
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from zkmanager import updater
    k = Ed25519PrivateKey.generate()
    monkeypatch.setattr(updater, "UPDATE_PUB", base64.b64encode(k.public_key().public_bytes(S.Encoding.Raw, S.PublicFormat.Raw)).decode())
    data = b"installer-bytes"
    m = {"version": "9.9.9", "url": "https://x/m.exe", "sha256": hashlib.sha256(data).hexdigest(), "notes": "n"}
    m["sig"] = base64.b64encode(k.sign(updater.payload(m))).decode()

    class R:
        def __init__(s, b): s.b, s.headers, s.done = b, {"Content-Length": str(len(b))}, False
        def __enter__(s): return s
        def __exit__(s, *a): return False
        def read(s, n=-1):
            if n == -1: return s.b
            if s.done: return b""
            s.done = True; return s.b
    assert updater.check("6.1.0", lambda req, timeout=0: R(json.dumps(m).encode()))["version"] == "9.9.9"
    assert updater.check("9.9.9", lambda req, timeout=0: R(json.dumps(m).encode())) is None
    bad = dict(m, url="https://evil/m.exe")
    with pytest.raises(updater.UpdateError):
        updater.check("6.1.0", lambda req, timeout=0: R(json.dumps(bad).encode()))
    p = updater.download(m, opener=lambda req, timeout=0: R(data)); assert open(p, "rb").read() == data
    with pytest.raises(updater.UpdateError):
        updater.download(m, opener=lambda req, timeout=0: R(b"tampered"))
