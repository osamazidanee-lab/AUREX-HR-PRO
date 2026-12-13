"""100.10.1: سحب لكل جهاز بفترته، ضبط الساعة اليومي، كشف التلاعب، ملف تحويل البنك، لوحة المدير على الجوال،
توزيع التحديث من الجهاز الرئيسي، والفروع البعيدة."""
import csv, hashlib, json, os, sys
from datetime import datetime
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import anomalies, automation, bankfile, dashdata, mobile, netsys, schema, zkdevice
from zkdesk.repo import Repo
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, KEY); r.add_shift("ص"); return r


def did(repo, name):
    return next(d["id"] for d in repo.devices() if d["name"] == name)


# ---------- 5) سحب لكل جهاز بفترته
def test_per_device_interval(monkeypatch):
    monkeypatch.setattr(automation, "DEFAULT_ON", True)
    r = mk(); r.save_device(None, "أ", "10.0.0.1"); r.save_device(None, "ب", "10.0.0.2")
    a, b = did(r, "أ"), did(r, "ب")
    r.set_setting("sync_min", "30"); r.set_device_interval(b, 5)
    got = []
    monkeypatch.setattr(zkdevice, "collect", lambda repo, dev, limit=0, factory=None: got.append(dev["id"]) or {"new": 0})
    t0 = datetime(2026, 12, 11, 8, 0)
    assert set(automation.due_devices(r, t0)) == {a, b}
    automation.tick(r, now=t0); assert set(got) == {a, b}; got.clear()
    automation.tick(r, now=datetime(2026, 12, 11, 8, 6)); assert got == [b]; got.clear()     # ب كل 5 دقائق فقط
    automation.tick(r, now=datetime(2026, 12, 11, 8, 31)); assert set(got) == {a, b}
    assert automation.next_pull(r, r.device(b), datetime(2026, 12, 11, 8, 31)) == "08:36"
    r.set_setting("sync_min", "60"); assert automation.due_devices(r, datetime(2026, 12, 11, 9, 0)) == [b]   # العام كل ساعة: ب فقط
    automation.set_auto(r, False); assert automation.due_devices(r, datetime(2026, 12, 11, 12, 0)) == []     # 100.26.0: المفتاح يوقف الكل


# ---------- 6) ضبط الساعة يومياً
def test_daily_clock_sync(monkeypatch):
    r = mk(); r.save_device(None, "أ", "10.0.0.1"); r.save_device(None, "ب", "10.0.0.2")
    calls = []

    def st(dev, factory=None):
        calls.append(dev["name"])
        if dev["name"] == "ب":
            raise OSError("timeout")
    monkeypatch.setattr(zkdevice, "set_time", st)
    assert not automation.time_sync_due(r, datetime(2026, 12, 11, 7, 0))          # مطفأ افتراضياً
    r.set_setting("time_sync_on", "1"); r.set_setting("time_sync_at", "06:00")
    assert not automation.time_sync_due(r, datetime(2026, 12, 11, 5, 59))
    out = automation.tick(r, now=datetime(2026, 12, 11, 6, 1))
    assert sorted(calls) == ["أ", "ب"] and len(out["clocks"]) == 2
    assert "1/2" in r.setting("time_sync_status") and "ب" in r.setting("time_sync_status")
    calls.clear(); automation.tick(r, now=datetime(2026, 12, 11, 9, 0)); assert calls == []          # مرة واحدة باليوم
    automation.tick(r, now=datetime(2026, 12, 12, 6, 0)); assert len(calls) == 2


# ---------- 7) كشف التلاعب
def test_detect_patterns():
    P = lambda c, t, d=1: {"code": c, "ts": "2026-12-%s" % t, "device_id": d}
    ps = [P("1", "01 08:00:00"), P("2", "01 08:00:06"),         # زوج
          P("1", "02 08:01:00"), P("2", "02 08:01:09"),         # نفس الزوج يوم ثاني → عالية
          P("3", "01 10:00:00"), P("4", "01 10:05:00"),         # 5 دقائق: طبيعي
          P("5", "01 09:00:00", 1), P("5", "01 09:00:40", 2),   # تنقّل مستحيل
          ] + [P("6", "03 %02d:00:00" % h) for h in range(8, 16)]   # 8 بصمات
    cases, pairs = anomalies.detect(ps, {"1": "أحمد", "2": "سامي"}, {1: "الرئيسي", 2: "المخزن"}, max_per_day=6, pair_repeat=2)
    kinds = {}
    for c in cases:
        kinds.setdefault(c["kind"], []).append(c)
    assert len(kinds["buddy"]) == 2 and all(c["level"] == "high" for c in kinds["buddy"])
    assert pairs[0]["names"] == ["أحمد", "سامي"] and pairs[0]["days"] == 2
    assert kinds["teleport"][0]["codes"] == ["5"] and kinds["teleport"][0]["level"] == "high"
    assert kinds["excessive"][0]["codes"] == ["6"] and "8 بصمة" in kinds["excessive"][0]["detail"]
    assert not any("3" in c["codes"] for c in cases)
    door = anomalies.detect(ps, door_ids={2})[0]
    assert not any(c["kind"] == "teleport" for c in door)                                    # أجهزة الأبواب مستثناة


def test_tamper_alert_once(monkeypatch):
    r = mk(); r.save_device(None, "أ", "10.0.0.1"); d = did(r, "أ")
    r.add_employee(code="1", name_ar="أحمد"); r.add_employee(code="2", name_ar="سامي")
    now = datetime.now()
    day = now.strftime("%Y-%m-%d")
    r.add_punches(d, [("1", day + " 00:00:01", 0, 0), ("2", day + " 00:00:03", 0, 0)])
    r.set_setting("tamper_pair_repeat", "1")                      # حتى تُعتبر المرة الأولى عالية للاختبار
    r.set_secret("tg_token", "1:abc"); r.set_setting("tg_chat", "5")
    sent = []
    from zkdesk import tgreport
    monkeypatch.setattr(tgreport, "send", lambda tok, chat, text, opener=None: sent.append(text))
    assert len(anomalies.alert_new(r, now)) == 1 and "سامي" in sent[0]
    assert anomalies.alert_new(r, now) == [] and len(sent) == 1


# ---------- 9) ملف تحويل البنك
def test_bank_file(tmp_path):
    E = lambda **k: {"code": "1", "name": "x", "pay_method": "bank", "bank_name": "بنك فلسطين", "bank_account": "", "bank_iban": "", "national_id": "", **k}
    res = [{"emp": E(code="1", name="أحمد", bank_account="0012345", bank_iban="ps92 palS 000", national_id="900"), "pay": {"net": 2500.456}},
           {"emp": E(code="2", name="سامي", pay_method="cash", bank_account="1"), "pay": {"net": 100}},
           {"emp": E(code="3", name="منى"), "pay": {"net": 300}},
           {"emp": E(code="4", name="هبة", bank_account="7"), "pay": {"net": 0}}]
    rows, skipped = bankfile.rows_from_payroll(res, "2026-12")
    assert len(rows) == 1 and rows[0]["iban"] == "PS92PALS000" and rows[0]["amount"] == "2500.46"
    assert {n for n, _ in skipped} == {"سامي", "منى", "هبة"}
    assert len(bankfile.rows_from_payroll(res, "2026-12", only_bank=False)[0]) == 2
    p = bankfile.write_csv(str(tmp_path / "b.csv"), rows)
    raw = open(p, "rb").read(); assert raw.startswith(b"\xef\xbb\xbf")
    got = list(csv.reader(open(p, encoding="utf-8-sig")))
    assert got[0][2] == "اسم الموظف" and got[1][5] == "0012345"
    from openpyxl import load_workbook
    x = bankfile.write_xlsx(str(tmp_path / "b.xlsx"), rows, "2026-12", "شركتي", "ACC-1")
    ws = load_workbook(x).active
    vals = [c.value for row in ws.iter_rows() for c in row]
    assert "أحمد" in vals and 2500.46 in vals and "ACC-1" in vals


# ---------- 12) لوحة المدير على الجوال
def test_manager_dashboard():
    r = mk(); r.set_setting("mobile_enabled", "1")
    from zkapp import security
    r.db.insert("users", {"username": "boss", "full_name": "المدير", "pass_hash": security.hash_pw("Str0ng!Pass"), "role": "admin", "perms": "*", "created": "x"})
    r.db.insert("users", {"username": "clerk", "full_name": "موظف", "pass_hash": security.hash_pw("Str0ng!Pass"), "role": "custom", "perms": "employees", "created": "x"})
    r.add_employee(code="1", name_ar="أحمد")
    st = mobile.State(r)
    ip = "192.168.1.50"
    s, ct, page = mobile.handle(st, "GET", "/dash", b"", {}, ip)
    assert s == 200 and "لوحة المدير".encode() in page
    with pytest.raises(mobile.ApiError) as e:
        mobile.handle(st, "POST", "/dash/login", json.dumps({"u": "boss", "p": "bad"}).encode(), {}, ip)
    assert e.value.status == 401
    with pytest.raises(mobile.ApiError):
        mobile.handle(st, "POST", "/dash/login", json.dumps({"u": "clerk", "p": "Str0ng!Pass"}).encode(), {}, ip)   # لا صلاحية تقارير
    s, _, b = mobile.handle(st, "POST", "/dash/login", json.dumps({"u": "boss", "p": "Str0ng!Pass"}).encode(), {}, ip)
    tok = json.loads(b)["token"]
    with pytest.raises(mobile.ApiError):
        mobile.handle(st, "GET", "/dash/data", b"", {"X-Dash": "wrong"}, ip)
    s, _, b = mobile.handle(st, "GET", "/dash/data", b"", {"X-Dash": tok}, ip)
    d = json.loads(b)
    assert s == 200 and set(d["counts"]) >= {"present", "late", "absent", "leave", "waiting", "rate"}
    with pytest.raises(mobile.ApiError):                                               # من خارج الشبكة المحلية
        mobile.handle(st, "GET", "/dash", b"", {}, "8.8.8.8")


def test_today_summary_counts():
    r = mk(); r.save_device(None, "أ", "10.0.0.1"); d = did(r, "أ")
    r.add_employee(code="1", name_ar="أحمد"); r.add_employee(code="2", name_ar="سامي")
    now = datetime(2026, 12, 7, 23, 0)                                                   # اثنين
    r.add_punches(d, [("1", now.strftime("%Y-%m-%d") + " 07:55:00", 0, 0), ("1", now.strftime("%Y-%m-%d") + " 15:05:00", 0, 0)])
    s = dashdata.today_summary(r, now)
    assert s["counts"]["present"] == 1 and s["present"][0]["name"] == "أحمد"
    assert s["counts"]["present"] + s["counts"]["absent"] + s["counts"]["waiting"] + s["counts"]["leave"] == 2


# ---------- 3) توزيع التحديث من الجهاز الرئيسي  /  4) الفروع البعيدة
def test_update_distribution(tmp_path, monkeypatch):
    # 100.29.2: النشر للفروع يحتاج توقيع latest.json بمفتاح التحديثات (مفتاح اختبار هنا)
    import base64
    from cryptography.hazmat.primitives import serialization as _s
    from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
    from zkdesk import protect
    k = Ed25519PrivateKey.generate()
    monkeypatch.setattr(protect, "UPDATE_PUB", base64.b64encode(k.public_key().public_bytes(_s.Encoding.Raw, _s.PublicFormat.Raw)).decode())
    r = mk(); netsys.ensure_table(r.db)
    exe = tmp_path / "AUREX_HR_PRO_Setup_100.10.1.exe"; exe.write_bytes(b"MZ" + os.urandom(5000))
    sha = hashlib.sha256(exe.read_bytes()).hexdigest()
    url = "https://example.invalid/AUREX_HR_PRO_Setup_100.10.1.exe"
    sig = base64.b64encode(k.sign(protect.manifest_payload({"version": "100.10.1", "url": url, "sha256": sha}))).decode()
    with pytest.raises(ValueError):
        netsys.publish_update(r.db, str(exe), "100.10.1", "0" * 64, url=url, sig=sig)
    netsys.publish_update(r.db, str(exe), "100.10.1", sha, "ملاحظات", url=url, sig=sig)
    info = netsys.update_info(r.db)
    assert info["version"] == "100.10.1" and info["size"] == exe.stat().st_size
    assert netsys.branch_needs_update(r.db, "10.12.0")["version"] == "100.10.1"
    assert not netsys.branch_needs_update(r.db, "100.10.1")
    out = netsys.fetch_update(r.db, str(tmp_path / "dl"))
    assert open(out, "rb").read() == exe.read_bytes()
    netsys.set_forced(r.db, True); assert netsys.update_info(r.db)["forced"]


def test_remote_branch_site_and_public(tmp_path):
    r = mk(); netsys.ensure_table(r.db)
    netsys.heartbeat(r.db, "branch", "u", "100.10.1", host="PC-NABLUS", site="فرع نابلس")
    c = netsys.clients(r.db)[0]
    assert c["site"] == "فرع نابلس"
    assert netsys.is_private("192.168.1.5,1433") and netsys.is_private("100.70.1.2") and not netsys.is_private("myco.ddns.net,1433")


def test_new_screens_render(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    pytest.importorskip("PySide6")
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import pages, sys_pages, tamperpage, theme
    from zkdesk.gui import app as gui
    pages.SYNC = True
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    r = mk(); r.save_device(None, "المدخل", "10.0.0.1"); d = did(r, "المدخل")
    r.add_employee(code="1", name_ar="أحمد"); r.add_employee(code="2", name_ar="سامي")
    today = datetime.now().strftime("%Y-%m-%d")
    r.add_punches(d, [("1", today + " 00:00:01", 0, 0), ("2", today + " 00:00:04", 0, 0)])
    r.set_setting("tamper_pair_repeat", "1")

    class L:
        info = {"features": ["hr"], "name": "x", "exp": None}
        def limits(self): return (2, 1)
        def has(self, f): return True
    tp = tamperpage.TamperPage(r, L()); tp.refresh()
    assert tp.t.rowCount() >= 1 and tp.pt.rowCount() == 1
    ap = sys_pages.AutoPage(r, L()); ap.refresh()
    assert ap.dev_t.cellWidget(0, 2) is not None
    ap.dev_t.cellWidget(0, 2).setValue(7); assert int(r.device(d)["sync_min"]) == 7
    res = [{"emp": {**r.employees()[0], "bank_account": "123"}, "pay": {"net": 1000.0}}]
    dlg = pages.BankFileDialog(None, r, res, "2026-12"); assert "1 موظف" in dlg.info.text()
    assert gui.VERSION.startswith("100.") and int(gui.VERSION.split(".")[1]) >= 10 and "IT-OSAMA ZIDAN" in gui.VERSION_TAG


def test_busy_queue_is_not_buddy_but_habit_is():
    """طابور مزدحم: تزامن عابر لا يُعرض؛ زوج يتزامن في أغلب أيامه = خطورة عالية."""
    P = lambda c, t: {"code": c, "ts": t, "device_id": 1}
    ps = []
    for day in range(1, 21):
        d = "2026-11-%02d" % day
        ps += [P("1", d + " 08:00:00"), P("2", d + " 08:00:05")] if day % 4 else [P("1", d + " 08:00:00"), P("2", d + " 08:30:00")]
        ps += [P("3", d + " 07:50:00"), P("4", d + " 07:%02d:00" % (50 if day in (3, 11) else 20))]   # صدفة يومين من 20
    cases, pairs = anomalies.detect(ps)
    assert [p["codes"] for p in pairs] == [("1", "2")] and pairs[0]["level"] == "high" and pairs[0]["both"] == 20
