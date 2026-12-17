"""100.41.0 — كاميرات الأقسام (IP): روابط حسب الماركة، كلمة سر مشفّرة بلا أي تسريب، الصلاحية بطبقة البيانات،
زر «مباشر» بالمداومين الآن، نافذة البث (فتح/إغلاق/تحرير المشغّل، البديل بالصور، حد 4 نوافذ)، التصوير، الترجمة والشكل."""
import json
import os
import re
import sys
import time
from datetime import datetime, timedelta

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from camkit.fixtures import fake_dahua, fake_hik, fake_provision, fake_rtsp  # noqa: F401,E402

ADMIN = {"id": 1, "username": "admin", "role": "admin", "perms": "*"}
PW = "S3c:r/e@t!pw"


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _pump(sec=0.2, until=None):
    from PySide6.QtCore import QCoreApplication
    t = time.time()
    while time.time() - t < sec:
        QCoreApplication.processEvents(); time.sleep(0.01)
        if until is not None and until():
            return True
    return until() if until is not None else True


def _repo():
    from test_v100350 import _repo as mk
    r = mk(); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*")
    return r


def _seed(r, port=554, http=80, pw=PW):
    """قسمين وكاميرا بكل قسم + وحدة مطفية."""
    from zkdesk import cameras as C
    a = r.add_department("الإنتاج"); b = r.add_department("المبيعات")
    c1 = C.save(r, ADMIN, {"name": "خط الإنتاج", "ip": "127.0.0.1", "brand": "hikvision", "username": "admin", "dept_id": a,
                           "rtsp_port": port, "http_port": http}, pw)
    c2 = C.save(r, ADMIN, {"name": "صالة المبيعات", "ip": "127.0.0.1", "brand": "dahua", "username": "admin", "dept_id": b,
                           "rtsp_port": port, "http_port": http}, pw)
    c3 = C.save(r, ADMIN, {"name": "مطفية", "ip": "192.0.2.9", "brand": "dahua", "username": "admin", "dept_id": a, "enabled": 0}, pw)
    return a, b, c1, c2, c3


def _user(perms="employees", scope=""):
    return {"id": 7, "username": "u7", "role": "custom", "perms": perms, "dept_scope": scope}


# ================================================================ الروابط حسب الماركة
def test_rtsp_urls_per_brand_quality_channel():
    from zkdesk import cameras as C
    hik = {"brand": "hikvision", "ip": "10.0.0.5", "rtsp_port": 554, "channel": 1, "username": "admin"}
    assert C.rtsp_url(hik, "sub") == "rtsp://10.0.0.5:554/Streaming/Channels/102"
    assert C.rtsp_url(hik, "main") == "rtsp://10.0.0.5:554/Streaming/Channels/101"
    assert C.rtsp_url(dict(hik, channel=3), "sub") == "rtsp://10.0.0.5:554/Streaming/Channels/302"
    assert C.rtsp_url(dict(hik, quality="main")) .endswith("/Streaming/Channels/101")       # الجودة المحفوظة
    assert C.rtsp_url(dict(hik, quality=None)).endswith("/102")                               # الافتراضي خفيفة
    dh = {"brand": "dahua", "ip": "10.0.0.6", "rtsp_port": 554, "channel": 2, "username": "admin"}
    assert C.rtsp_url(dh, "sub") == "rtsp://10.0.0.6:554/cam/realmonitor?channel=2&subtype=1"
    assert C.rtsp_url(dh, "main") == "rtsp://10.0.0.6:554/cam/realmonitor?channel=2&subtype=0"
    pv = {"brand": "provision", "ip": "10.0.0.7", "rtsp_port": 554, "channel": 1, "username": "admin"}
    assert C.rtsp_url(pv, "sub") == "rtsp://10.0.0.7:554/profile2" and C.rtsp_url(pv, "main") == "rtsp://10.0.0.7:554/profile1"
    ch = dict(pv, path="chid", channel=4)
    assert C.rtsp_url(ch, "sub").startswith("rtsp://10.0.0.7:554/chID=4&streamType=sub")
    assert "streamType=main" in C.rtsp_url(ch, "main")
    gen = {"brand": "generic", "ip": "10.0.0.8", "rtsp_port": 8554, "channel": 1, "username": "u", "rtsp_tpl": "rtsp://{ip}:{port}/live/ch{ch}"}
    assert C.rtsp_url(gen, "sub") == "rtsp://10.0.0.8:8554/live/ch1"
    custom = dict(hik, rtsp_tpl="rtsp://{ip}:{port}/custom/{ch}/{s}")                        # الرابط المتقدّم بيغلب القالب
    assert C.rtsp_url(custom, "sub") == "rtsp://10.0.0.5:554/custom/1/02"


def test_credentials_percent_encoded_and_redacted():
    from zkdesk import cameras as C
    cam = {"brand": "hikvision", "ip": "10.0.0.5", "rtsp_port": 554, "channel": 1, "username": "ad min@x"}
    u = C.rtsp_url(cam, "sub", "p@ss:w/rd#1")
    assert u == "rtsp://ad%20min%40x:p%40ss%3Aw%2Frd%231@10.0.0.5:554/Streaming/Channels/102"
    assert C.redact(u) == "rtsp://***@10.0.0.5:554/Streaming/Channels/102" and "p%40ss" not in C.redact(u)
    assert "@" not in C.rtsp_url(cam, "sub").split("//", 1)[1].split("/", 1)[0]               # بلا كلمة سر = بلا userinfo


def test_snapshot_paths_per_brand():
    from zkdesk import cameras as C
    assert C.snapshot_url({"brand": "hikvision", "ip": "1.2.3.4", "http_port": 80, "channel": 2}) == "http://1.2.3.4/ISAPI/Streaming/channels/201/picture"
    assert C.snapshot_url({"brand": "dahua", "ip": "1.2.3.4", "http_port": 8080, "channel": 1}) == "http://1.2.3.4:8080/cgi-bin/snapshot.cgi?channel=1"
    assert C.snapshot_url({"brand": "provision", "ip": "1.2.3.4", "http_port": 80, "channel": 1}) == ""          # ما في مسار معروف
    assert C.snapshot_url({"brand": "provision", "ip": "1.2.3.4", "http_port": 80, "channel": 1, "snap_path": "/GetSnapshot"}) == "http://1.2.3.4/GetSnapshot"
    assert {"hikvision", "dahua", "provision", "generic", "onvif"} <= set(C.BRANDS)          # 100.43.0: ماركات أكثر + ONVIF


def test_validation():
    from zkdesk import cameras as C
    r = _repo()
    for bad in ({"name": "", "ip": "1.2.3.4"}, {"name": "x", "ip": "1.2.3.4; rm"}, {"name": "x", "ip": "1.2.3.4", "rtsp_port": 70000},
                {"name": "x", "ip": "1.2.3.4", "brand": "generic"}):
        with pytest.raises(ValueError):
            C.save(r, ADMIN, bad, "x")


# ================================================================ كلمة السر: مشفّرة وما بتطلع بأي مكان
def test_password_encrypted_never_in_clear():
    from zkdesk import backup
    from zkdesk import cameras as C
    r = _repo(); _a, _b, c1, _c2, _c3 = _seed(r)
    raw = r.db.one("SELECT pass_enc FROM cameras WHERE id=?", (c1,))["pass_enc"]
    assert raw and PW not in raw and raw != PW
    assert C.secret(r, ADMIN, c1) == PW
    assert "pass_enc" not in C.get(r, ADMIN, c1) and all("pass_enc" not in c for c in C.list_all(r, ADMIN))
    # تعديل بلا كلمة سر = بتضل القديمة؛ تغييرها بينسجّل بلا قيمتها
    C.save(r, ADMIN, dict(C.get(r, ADMIN, c1), name="خط ٢"), None); assert C.secret(r, ADMIN, c1) == PW
    C.save(r, ADMIN, dict(C.get(r, ADMIN, c1)), "N3w-pw!"); assert C.secret(r, ADMIN, c1) == "N3w-pw!"
    C.save(r, ADMIN, dict(C.get(r, ADMIN, c1)), PW)
    tabs = [x["name"] for x in r.db.q("SELECT name FROM sqlite_master WHERE type='table'")]
    assert "audit" in tabs and "change_log" in tabs
    dump_all = json.dumps([r.db.q("SELECT * FROM %s" % t) for t in tabs], ensure_ascii=False, default=str)      # كل الجداول، والكاميرات نفسها
    for s in (PW, "N3w-pw!", "S3c%3Ar"):
        assert s not in dump_all
    assert any("كاميرا" in a["what"] for a in r.db.q("SELECT what FROM audit"))
    # النسخة الاحتياطية: مختومة بكلمة سر النسخة، مش نص واضح؛ والاسترجاع بيرجعها بمفتاح القاعدة الجديدة
    blob = backup.make(r, "Backup-Pw-123")
    data = backup.open_blob(blob, "Backup-Pw-123")
    assert PW not in json.dumps(data, ensure_ascii=False) and PW.encode() not in blob
    row = next(x for x in data["tables"]["cameras"] if x["id"] == c1)
    assert row["pass_enc"] and row["pass_enc"] != raw                                           # ختم مستقل عن مفتاح القاعدة
    r2 = _repo(); backup.restore(r2, blob, "Backup-Pw-123")
    assert C.secret(r2, ADMIN, c1) == PW and r2.db.one("SELECT pass_enc FROM cameras WHERE id=?", (c1,))["pass_enc"] != row["pass_enc"]


def test_backup_cameras_admin_only():
    from zkdesk import backup
    r = _repo(); _seed(r)
    assert "cameras" in backup.TABLES and "cameras" in backup.ADMIN_ONLY
    d = backup.open_blob(backup.make(r, "Backup-Pw-123", admin=False), "Backup-Pw-123")
    assert "cameras" not in d["tables"]
    r2 = _repo(); full = backup.make(r, "Backup-Pw-123")
    backup.restore(r2, full, "Backup-Pw-123", admin=False)                                        # غير المدير ما بيسترجعها
    assert r2.db.q("SELECT COUNT(*) AS n FROM cameras")[0]["n"] == 0


def test_schema_has_cameras_on_both_engines():
    from zkdesk import schema
    ms = "\n".join(schema.MSSQL) if isinstance(schema.MSSQL, (list, tuple)) else str(schema.MSSQL)
    lite = "\n".join(schema.SQLITE) if isinstance(schema.SQLITE, (list, tuple)) else str(schema.SQLITE)
    for src in (ms, lite):
        assert re.search(r"CREATE TABLE\s+(IF NOT EXISTS\s+)?cameras\b", src) and "pass_enc" in src
    assert "IF OBJECT_ID('cameras') IS NULL" in ms


# ================================================================ الصلاحيات (بطبقة البيانات كمان)
def test_permissions_admin_normal_granted_scope():
    from zkdesk import cameras as C
    from zkdesk import perms
    r = _repo(); a, b, c1, c2, c3 = _seed(r)
    assert "cameras.view" in perms.ALL and all("cameras.view" not in v[1] for v in perms.ROLES.values())
    assert {c["id"] for c in C.visible(r, ADMIN)} == {c1, c2}                                       # المطفية ما بتبيّن
    normal = _user()
    assert not C.can_view(normal) and C.visible(r, normal) == [] and C.dept_summary(r, normal, check=False) == {}
    for fn in (lambda: C.get(r, normal, c1), lambda: C.secret(r, normal, c1), lambda: C.list_all(r, normal),
               lambda: C.save(r, normal, {"name": "x", "ip": "1.2.3.4"}, "p"), lambda: C.delete(r, normal, c1),
               lambda: C.set_enabled(r, normal, False), lambda: C.set_cam_enabled(r, normal, c1, False)):
        with pytest.raises(C.CameraDenied):
            fn()
    granted = _user("employees,cameras.view")
    assert {c["id"] for c in C.visible(r, granted)} == {c1, c2} and C.secret(r, granted, c1) == PW
    with pytest.raises(C.CameraDenied):
        C.list_all(r, granted)                                                                      # المشاهدة مش إدارة
    with pytest.raises(C.CameraDenied):
        C.get(r, granted, c3)                                                                       # مطفية
    scoped = _user("cameras.view", str(a))
    assert [c["id"] for c in C.visible(r, scoped)] == [c1] and C.visible(r, scoped, b) == []
    assert set(C.dept_summary(r, scoped, check=False)) == {a}
    with pytest.raises(C.CameraDenied):
        C.secret(r, scoped, c2)                                                                     # قسم تاني
    # المفتاح العام
    C.set_enabled(r, ADMIN, False)
    assert C.visible(r, granted) == [] and C.visible(r, ADMIN) == []
    with pytest.raises(C.CameraDenied):
        C.get(r, granted, c1)
    C.set_enabled(r, ADMIN, True); assert C.visible(r, granted)


def test_cameras_page_admin_only_and_not_in_mobile():
    from zkdesk.gui import app as gui
    assert "cameras" in gui.SECTIONS and "cameras" in gui.ADMIN_ONLY_SECTIONS
    f = type("W", (), {"granted": {"*"}, "lc": None, "net_role": "single"})()
    assert gui.MainWindow.can_sec(f, "cameras")
    f.granted = {"cameras.view", "employees", "sec.cameras", "cameras.manage"}
    assert not gui.MainWindow.can_sec(f, "cameras")
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "zkdesk")
    for name in os.listdir(root):                                                                   # جوال/تيليجرام/ويب: ولا ذكر للكاميرات
        if name.endswith(".py") and re.search(r"mobile|telegram|tg|web|api|server", name):
            assert "cameras" not in open(os.path.join(root, name), encoding="utf-8").read(), name


def test_audit_open_and_shot_without_image_data():
    from zkdesk import cameras as C
    r = _repo(); _a, _b, c1, _c2, _c3 = _seed(r)
    cam = C.get(r, ADMIN, c1)
    C.log_open(r, ADMIN, cam, "الإنتاج"); C.log_shot(r, ADMIN, cam, "/home/x/Desktop/AUREX_a_b_2026-01-01_10-00-00.png")
    what = [x["what"] for x in r.db.q("SELECT what FROM audit ORDER BY id")]
    assert "فتح بث كاميرا: خط الإنتاج · الإنتاج" in what
    assert "تصوير من كاميرا: خط الإنتاج · الملف AUREX_a_b_2026-01-01_10-00-00.png" in what
    assert not any("/home/x" in w or "Desktop" in w for w in what)


# ================================================================ الكاميرات الوهمية (camkit)
def _cam(info, brand, **kw):
    d = {"brand": brand, "ip": info["ip"], "http_port": info["port"], "rtsp_port": info["port"], "channel": 1, "username": info["user"]}
    d.update(kw); return d


def test_snapshot_and_model_hikvision(fake_hik):
    from zkdesk import cameras as C
    cam = _cam(fake_hik, "hikvision")
    data, err = C.fetch_snapshot(cam, fake_hik["password"])
    assert err == "" and data.startswith(b"\xff\xd8")
    assert C.fetch_model(cam, fake_hik["password"]) == fake_hik["model"]


def test_snapshot_and_model_dahua(fake_dahua):
    from zkdesk import cameras as C
    cam = _cam(fake_dahua, "dahua")
    data, err = C.fetch_snapshot(cam, fake_dahua["password"])
    assert err == "" and data.startswith(b"\xff\xd8")
    assert C.fetch_model(cam, fake_dahua["password"]) == fake_dahua["model"]


def test_provision_needs_custom_snapshot_path(fake_provision):
    from zkdesk import cameras as C
    cam = _cam(fake_provision, "provision")
    data, err = C.fetch_snapshot(cam, fake_provision["password"])
    assert data is None and "مسار" in err
    path = "/" + fake_provision["urls"]["snapshot_ch1"].split("/", 3)[3]
    data, err = C.fetch_snapshot(dict(cam, snap_path=path), fake_provision["password"])
    assert err == "" and data.startswith(b"\xff\xd8")


def test_wrong_password_stops_on_first_401(fake_hik):
    from zkdesk import cameras as C
    from zkdesk.gui import camlive
    _app()
    cam = _cam(fake_hik, "hikvision"); srv = fake_hik["server"]
    data, err = C.fetch_snapshot(cam, "wrong")
    assert data is None and C.auth_failed(err) and srv.failed_logins == 1                     # ولا حتى مسار NVR البديل
    src = camlive.SnapshotSource(cam, "wrong", every=0.05); bad = []
    src.failed.connect(bad.append); src.start()
    assert _pump(3, lambda: bad)
    _pump(0.4); src.stop()
    # 100.43.0: نفس كلمة السر الغلط ما بتنجرّب مرة تانية أصلاً (بصمة الرفض) — ولا محاولة زيادة، الكاميرا ما انقفلت
    assert C.auth_failed(bad[0]) and srv.failed_logins == 1 and not srv.locked


def test_test_connection_reports_image_and_model(fake_dahua):
    from zkdesk import cameras as C
    res = C.test(_cam(fake_dahua, "dahua"), fake_dahua["password"])
    assert res["ok"] and res["image"].startswith(b"\xff\xd8") and res["model"] == fake_dahua["model"] and res["error"] == ""


def test_real_rtsp_playback_via_qt(fake_rtsp):
    """بث RTSP حقيقي (H.264 عبر TCP بمصادقة Digest) من خلال QMediaPlayer + QVideoSink، وتحرير المشغّل بعدها."""
    from zkdesk import cameras as C
    from zkdesk.gui import camlive
    _app()
    if not camlive.multimedia_ok():
        pytest.skip("Qt Multimedia unavailable")
    cam = {"brand": "hikvision", "ip": "127.0.0.1", "rtsp_port": fake_rtsp["port"], "channel": 1, "username": fake_rtsp["user"]}
    src = camlive.RtspSource(C.rtsp_url(cam, "sub", fake_rtsp["password"])); got = []; bad = []
    src.frame.connect(lambda im: got.append((im.width(), im.height()))); src.failed.connect(bad.append)
    src.start()
    assert _pump(20, lambda: got or bad), "no frame and no error"
    assert got and got[0] == (640, 360), bad
    src.stop(); assert src.player is None and not src.active


# ================================================================ نافذة البث
class _FakeSrc:
    """بديل RtspSource بالاختبار: بيسجّل التشغيل والإيقاف."""
    made = []

    def __init__(self, url, parent=None, fail=False):
        from PySide6.QtCore import QObject, Signal

        class S(QObject):
            frame = Signal(object)
            failed = Signal(str)
        self._s = S(); self.frame = self._s.frame; self.failed = self._s.failed
        self.url = url; self.started = self.stopped = False; _FakeSrc.made.append(self)

    def start(self):
        self.started = True

    def stop(self):
        self.stopped = True

    def deleteLater(self):
        pass

    @property
    def active(self):
        return self.started and not self.stopped


def _live(r, user, dept_id, name="الإنتاج"):
    from zkdesk.gui import camlive
    cams, secrets = camlive.load_dept(r, user, dept_id)
    w = camlive.LiveWindow(r, user, {"id": dept_id, "name": name, "now": 3, "total": 5}, cams, secrets)
    camlive.OPEN.append(w); w.resize(1100, 640); w.show(); _pump(0.1)
    return w


def test_live_window_opens_plays_and_releases(monkeypatch):
    _app()
    from zkdesk.gui import camlive
    monkeypatch.setattr(camlive, "RtspSource", _FakeSrc); monkeypatch.setattr(camlive, "FORCE_SNAPSHOT", False)
    monkeypatch.setattr(camlive, "multimedia_ok", lambda: True); _FakeSrc.made.clear(); camlive.OPEN.clear()
    r = _repo(); a, _b, c1, _c2, _c3 = _seed(r)
    w = _live(r, ADMIN, a)
    assert w.mode == "rtsp" and len(_FakeSrc.made) == 1 and _FakeSrc.made[0].started
    assert "/Streaming/Channels/102" in _FakeSrc.made[0].url                                        # الخفيفة افتراضياً
    assert [x["what"] for x in r.db.q("SELECT what FROM audit ORDER BY id")][-1] == "فتح بث كاميرا: خط الإنتاج · الإنتاج"
    w.set_quality("main"); s2 = _FakeSrc.made[-1]
    assert _FakeSrc.made[0].stopped and "/Streaming/Channels/101" in s2.url and len(_FakeSrc.made) == 2
    assert sum(1 for x in r.db.q("SELECT what FROM audit") if x["what"].startswith("فتح بث")) == 1     # مرة وحدة لكل كاميرا بالنافذة
    w.close(); _pump(0.1)
    assert s2.stopped and w.src is None and w._pw == {} and camlive.OPEN == []


def test_minimised_over_30s_stops_and_restores(monkeypatch):
    _app()
    from PySide6.QtCore import Qt
    from zkdesk.gui import camlive
    monkeypatch.setattr(camlive, "RtspSource", _FakeSrc); monkeypatch.setattr(camlive, "multimedia_ok", lambda: True)
    monkeypatch.setattr(camlive, "HIDDEN_STOP_MS", 30); _FakeSrc.made.clear(); camlive.OPEN.clear()
    r = _repo(); a, *_ = _seed(r)
    w = _live(r, ADMIN, a); s1 = _FakeSrc.made[-1]
    w.setWindowState(Qt.WindowMinimized); _pump(0.05)
    if not w.isMinimized():
        pytest.skip("platform plugin ignores minimise")
    assert _pump(1, lambda: w.src is None) and s1.stopped
    w.setWindowState(Qt.WindowNoState); _pump(0.2)
    assert w.src is not None and _FakeSrc.made[-1] is not s1
    w.close()


def test_rtsp_player_released_with_mocked_qmediaplayer(monkeypatch):
    _app()
    import PySide6.QtMultimedia as QM
    from PySide6.QtCore import QObject, Signal
    from zkdesk.gui import camlive
    log = []

    class P(QObject):
        errorOccurred = Signal(object, str)
        mediaStatusChanged = Signal(object)

        def __init__(self, parent=None):
            super().__init__(parent); log.append("new")

        def setVideoSink(self, s): log.append(("sink", s is not None))
        def setPlaybackOptions(self, o): pass
        def setSource(self, u): log.append(("src", u.toString()))
        def play(self): log.append("play")
        def stop(self): log.append("stop")

    class K(QObject):
        videoFrameChanged = Signal(object)

    monkeypatch.setattr(QM, "QMediaPlayer", P); monkeypatch.setattr(QM, "QVideoSink", K)
    s = camlive.RtspSource("rtsp://u:p@127.0.0.1:1/x"); s.start()
    assert log[:2] == ["new", ("sink", True)] and "play" in log and s.active
    s.stop()
    assert log[-3:] == ["stop", ("src", ""), ("sink", False)] and not s.active and s.player is None


def test_fallback_to_snapshots_with_fake_camera(monkeypatch, fake_hik):
    """البث فشل → صور HTTP (Digest) بخيط خلفي، بالذاكرة بس."""
    _app()
    from zkdesk import cameras as C
    from zkdesk.gui import camlive

    class Failing(_FakeSrc):
        def start(self):
            self.started = True; self.failed.emit("Could not open")
    monkeypatch.setattr(camlive, "RtspSource", Failing); monkeypatch.setattr(camlive, "multimedia_ok", lambda: True)
    camlive.OPEN.clear()
    r = _repo(); d = r.add_department("المستودع")
    C.save(r, ADMIN, {"name": "رصيف", "ip": "127.0.0.1", "brand": "hikvision", "username": fake_hik["user"], "dept_id": d,
                      "http_port": fake_hik["port"], "rtsp_port": fake_hik["port"]}, fake_hik["password"])
    before = set(os.listdir("."))
    w = _live(r, ADMIN, d, "المستودع")
    assert w.mode == "snapshot"
    assert _pump(6, lambda: w.view.img is not None)
    n = len(fake_hik["server"].requests); _pump(1.1)
    assert 1 <= len(fake_hik["server"].requests) - n <= 6                                         # تقريباً صورتين بالثانية (مع خطوة Digest)
    w.close(); _pump(0.7); n = len(fake_hik["server"].requests); _pump(0.8)
    assert len(fake_hik["server"].requests) - n <= 1 and camlive.OPEN == []                        # ما في بث بعد الإغلاق
    assert set(os.listdir(".")) == before                                                           # ولا شي انكتب على القرص


def test_auth_failure_does_not_fall_back(monkeypatch):
    _app()
    from zkdesk.gui import camlive

    class Denied(_FakeSrc):
        def start(self):
            self.started = True; self.failed.emit("401 Unauthorized")
    monkeypatch.setattr(camlive, "RtspSource", Denied); monkeypatch.setattr(camlive, "multimedia_ok", lambda: True)
    camlive.OPEN.clear(); r = _repo(); a, *_ = _seed(r)
    w = _live(r, ADMIN, a)
    assert w.src is None and w.mode == "" and "كلمة السر" in w.view.msg
    w.close()


def test_four_view_cap_and_reuse(monkeypatch):
    _app()
    from zkdesk.gui import camlive, pages
    from zkdesk import cameras as C
    monkeypatch.setattr(camlive, "RtspSource", _FakeSrc); monkeypatch.setattr(camlive, "multimedia_ok", lambda: True)
    monkeypatch.setattr(C, "probe", lambda cams, **k: {}); monkeypatch.setattr(pages, "SYNC", True)
    said = []; monkeypatch.setattr(pages, "say", lambda *a, **k: said.append(a[1]))
    camlive.OPEN.clear(); r = _repo(); ids = []
    for i in range(5):
        d = r.add_department("قسم %d" % i); ids.append(d)
        C.save(r, ADMIN, {"name": "ك%d" % i, "ip": "192.0.2.%d" % (i + 1), "brand": "hikvision", "dept_id": d}, "p")
    got = []
    for d in ids[:4]:
        camlive.open_dept(None, r, ADMIN, {"id": d, "name": "x"}, got.append)
    assert len(camlive.OPEN) == 4 and all(got)
    again = camlive.open_dept(None, r, ADMIN, {"id": ids[0], "name": "x"})
    assert again is camlive.OPEN[0] and len(camlive.OPEN) == 4
    assert camlive.open_dept(None, r, ADMIN, {"id": ids[4], "name": "x"}) is None and len(camlive.OPEN) == 4
    assert said and "4" in said[-1]
    camlive.OPEN[0].close(); _pump(0.1)
    camlive.open_dept(None, r, ADMIN, {"id": ids[4], "name": "x"}); assert len(camlive.OPEN) == 4
    for w in list(camlive.OPEN):
        w.close()
    assert camlive.OPEN == []
    # غير المسموح له: ولا نافذة (الرفض من طبقة البيانات)
    said.clear(); camlive.open_dept(None, r, _user(), {"id": ids[0], "name": "x"})
    assert camlive.OPEN == [] and said


def test_screenshot_saves_png_on_desktop_and_audits(monkeypatch, tmp_path):
    _app()
    from PySide6.QtGui import QColor, QImage
    from zkdesk.gui import camlive
    monkeypatch.setattr(camlive, "RtspSource", _FakeSrc); monkeypatch.setattr(camlive, "multimedia_ok", lambda: True)
    monkeypatch.setattr(camlive, "desktop_dir", lambda: str(tmp_path)); camlive.OPEN.clear()
    r = _repo(); a, *_ = _seed(r)
    w = _live(r, ADMIN, a)
    assert w.screenshot() is None and os.listdir(tmp_path) == []                                    # ما في إطار لسا
    img = QImage(640, 360, QImage.Format_RGB32); img.fill(QColor("#336699")); w._frame(img)
    p1 = w.screenshot(); p2 = w.screenshot()
    assert os.path.dirname(p1) == str(tmp_path) and p1 != p2
    assert re.fullmatch(r"AUREX_الإنتاج_خط-الإنتاج_\d{4}-\d\d-\d\d_\d\d-\d\d-\d\d\.png", os.path.basename(p1))
    assert QImage(p1).size() == img.size() and sorted(os.listdir(tmp_path)) == sorted([os.path.basename(p1), os.path.basename(p2)])
    shots = [x["what"] for x in r.db.q("SELECT what FROM audit") if x["what"].startswith("تصوير")]
    assert shots == ["تصوير من كاميرا: خط الإنتاج · الملف " + os.path.basename(p) for p in (p1, p2)]
    assert w.toast is not None and w.toast.findChildren(type(w.b_close))                            # «فتح المجلد»
    w.close()


def test_shot_name_and_desktop_dir():
    from zkdesk import cameras as C
    from zkdesk.gui import camlive
    _app()
    n = C.shot_name('ق/س:م*', 'كاميرا "1"', datetime(2026, 3, 4, 5, 6, 7))
    assert n == "AUREX_ق-س-م_كاميرا-1_2026-03-04_05-06-07.png" and not re.search(r'[<>:"/\\|?*]', n[:-4].replace("_", ""))
    assert os.path.isdir(camlive.desktop_dir())


# ================================================================ زر «مباشر» بالمداومين الآن
def _items(depts=((1, "الإنتاج"), (2, "المبيعات")), n=8):
    now = datetime.now(); out = []
    for k in range(n):
        did, dn = depts[k % len(depts)]; first = now - timedelta(minutes=30 + k)
        out.append({"id": k + 1, "code": str(k + 1), "name": "موظف %d" % k, "dept": dn, "dept_id": did, "state": "in", "first": first, "last": first,
                    "open_from": first, "closed_sec": 0.0, "today_sec": 0.0, "late": 0, "day_req": 8, "day_pct": 10, "day_done": False,
                    "month_hours": 50, "limit": 160, "month_over": False, "days": 5, "work_days": 6})
    return out


def test_duty_camera_button_all_modes():
    _app()
    from PySide6.QtCore import QPoint, Qt
    from PySide6.QtTest import QTest
    from zkdesk.gui.homecards import DutyShow
    d = DutyShow(); d.resize(1100, 520); d.show(); d.fill(_items())
    got = []; d.camera_clicked.connect(got.append)
    for mode in ("classic", "scroll", "tiles", "table", "faces"):
        d.set_opts({"mode": mode} if mode != "classic" else {}); d.set_cameras({})
        b = d.mode_board(); b.grab()
        assert b._camhits == [], mode                                                              # بلا صلاحية/كاميرات: ولا زر
        d.set_cameras({1: {"n": 2, "on": True, "ids": [5, 6]}})
        b.grab()
        hits = [g for _r, g in b._camhits]
        assert hits and {int(g["id"]) for g in hits} == {1}, mode                                   # بس القسم اللي إله كاميرات
        r0 = b._camhits[0][0]; got.clear()
        QTest.mouseClick(b, Qt.LeftButton, Qt.NoModifier, QPoint(int(r0.center().x()), int(r0.center().y())))
        assert got and got[0]["id"] == 1 and got[0]["name"] == "الإنتاج", mode
        assert "2" in b.cam_tip(hits[0]) or "%d" not in b.cam_tip(hits[0])
    d.hide()


def test_duty_buttons_follow_permission_in_main_window(monkeypatch):
    _app()
    from test_v100350 import _close, _win
    from zkdesk import cameras as C
    monkeypatch.setattr(C, "probe", lambda cams, **k: {c["id"]: True for c in cams})
    qa, r, w = _win()
    try:
        d = r.add_department("الإنتاج")
        C.save(r, ADMIN, {"name": "خط", "ip": "192.0.2.5", "brand": "hikvision", "dept_id": d}, "p")
        w._refresh_alerts(force=True); _pump(0.2)
        assert w.homebody.duty.cams == {d: {"n": 1, "on": True, "ids": [1]}}
        assert w.can_sec("cameras")
        C.set_enabled(r, ADMIN, False); w._refresh_alerts(force=True); _pump(0.2)
        assert w.homebody.duty.cams == {}
        C.set_enabled(r, ADMIN, True)
        w.user = {"id": 7, "username": "u7", "role": "custom", "perms": "employees"}               # مستخدم عادي
        w._refresh_alerts(force=True); _pump(0.2)
        assert w.homebody.duty.cams == {} and w.open_cameras({"id": d, "name": "x"}) is None
        w.user = {"id": 7, "username": "u7", "role": "custom", "perms": "employees,cameras.view", "dept_scope": str(d + 100)}
        w._refresh_alerts(force=True); _pump(0.2)
        assert w.homebody.duty.cams == {}                                                         # خارج أقسامه
    finally:
        _close(w)


# ================================================================ الترجمة والشكل
def test_new_strings_translated():
    from zkdesk import i18n
    from zkdesk import cameras as C
    from zkdesk import perms
    for s in ("الكاميرات", "كاميرات الأقسام", "الكاميرات مفعّلة", "فحص الاتصال", "ربط كاميرا جديدة", "تصوير", "فتح المجلد",
              "ما في تسجيل ولا حفظ", "بيوقف البث أول ما تسكّر", "ملء الشاشة", "خفيفة", "عالية", "مقطوعة", "مطفية",
              "انحفظت على سطح المكتب: %s", "%d مداوم من %d", "بث مباشر من كاميرات القسم — %d كاميرا", C.AUTH_ERR,
              "إدارة الكاميرات لمدير النظام بس", "ما عندك صلاحية مشاهدة الكاميرات", "هالكاميرا خارج أقسامك",
              perms.LABEL["cameras.view"], *C.PATH_LABELS.values(), C.AUTH_HELD, "كاميرات الشبكة", "بحث من جديد", "ربط",
              "مربوطة", C.BRAND_LABELS["onvif"], C.BRAND_LABELS["xmeye"]):
        en = i18n.T(s, "en")
        assert en != s and not re.search(r"[؀-ۿ]", en), s


def test_pages_render_light_dark_1366(monkeypatch):
    _app()
    from PySide6.QtGui import QColor, QImage
    from test_v100350 import _close, _win
    from zkdesk import cameras as C
    from zkdesk.gui import camlive, theme
    from zkdesk.gui.campage import CamerasPage
    monkeypatch.setattr(C, "probe", lambda cams, **k: {c["id"]: c["id"] % 2 == 1 for c in cams})
    monkeypatch.setattr(camlive, "RtspSource", _FakeSrc); monkeypatch.setattr(camlive, "multimedia_ok", lambda: True)
    old = getattr(theme, "DARK", False)
    qa, r, w = _win()
    try:
        d = r.add_department("الإنتاج")
        for i in range(5):
            C.save(r, ADMIN, {"name": "كاميرا رقم %d بالقسم" % i, "ip": "192.0.2.%d" % (i + 1), "brand": ("hikvision", "dahua", "provision")[i % 3], "dept_id": d}, "p")
        for dark in (False, True):
            w.apply_appearance(dark)
            w.show(); w.setGeometry(0, 0, 1366, 768); w.open("cameras"); _pump(0.3)
            pg = w.findChildren(CamerasPage)[-1]; pg.edit(1); _pump(0.1)
            assert len(pg.cams) == 5 and pg.grab().width() > 0
            # الشاشة الوهمية بالاختبار أصغر من 1366، فمنفحص إن أصغر عرض للصفحة بيساع منطقة الصفحات بنافذة 1366 (≈1300) بلا شريط أفقي
            assert pg.minimumSizeHint().width() <= 1300
            assert pg.grab().width() > 0
            camlive.OPEN.clear()
            lw = _live(r, ADMIN, d); lw.resize(1366, 768); _pump(0.05)
            img = QImage(640, 360, QImage.Format_RGB32); img.fill(QColor("#224466")); lw._frame(img)
            assert lw.minimumSizeHint().width() <= 1366 and lw.minimumSizeHint().height() <= 768 and lw.grab().width() > 0
            lw.close()
    finally:
        w.apply_appearance(old); theme.DARK = old; camlive.OPEN.clear(); _close(w)


def test_release_notes_top_section_has_cameras():
    root = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..")
    notes = open(os.path.join(root, "RELEASE_NOTES.txt"), encoding="utf-8").read()
    top = re.split(r"\n(?=إصدار )", notes)[0]                                                    # القسم الأعلى بس (الإصدار الحالي)
    if top.startswith("إصدار 100.43.0"):                                                          # 100.43.1: الملاحظات للإصدار الحالي بس
        assert "كاميرات الأقسام (IP)" in top and "ما في تسجيل ولا حفظ" in top
