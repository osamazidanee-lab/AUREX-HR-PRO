"""100.43.0 — كاميرات الشبكة: اكتشاف تلقائي (WS-Discovery + فحص منافذ)، ONVIF (الروابط من الكاميرا نفسها)، ماركات أكثر،
وتصليحات: مسار صورة بيدل على بث ما بيعلّق، كلمة سر غلط ما بتنجرّب مرة تانية (قفل الكاميرا)، نتيجة فحص قديمة ما بتنحفظ
على كاميرا تانية، والعنوان مع منفذ بينرفض."""
import os
import sys
import threading
import time

import pytest

pytest.importorskip("PySide6")
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from camkit.fixtures import fake_hik, fake_mjpeg  # noqa: F401,E402
from camkit.onvif import FakeOnvif  # noqa: E402

ADMIN = {"id": 1, "username": "admin", "role": "admin", "perms": "*"}


def _app():
    from PySide6.QtWidgets import QApplication
    return QApplication.instance() or QApplication([])


def _repo():
    from test_v100350 import _repo as mk
    r = mk(); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*")
    return r


@pytest.fixture
def onvif():
    with FakeOnvif() as cam:
        yield cam


# ================================================================ الماركات والروابط
def test_more_brands_and_templates():
    from zkdesk import cameras as C
    for k in ("hikvision", "dahua", "provision", "ezviz", "uniview", "axis", "hanwha", "reolink", "tplink", "milesight",
              "vivotek", "bosch", "foscam", "xmeye", "onvif", "generic"):
        assert k in C.BRANDS and C.BRANDS[k]["rtsp_port"] and C.BRANDS[k]["http_port"]
    rl = {"brand": "reolink", "ip": "10.0.0.9", "channel": 3}
    assert C.rtsp_url(rl, "main") == "rtsp://10.0.0.9:554/h264Preview_03_main" and C.rtsp_url(rl, "sub").endswith("_03_sub")
    assert C.rtsp_url({"brand": "uniview", "ip": "10.0.0.2"}, "main") == "rtsp://10.0.0.2:554/unicast/c1/s0/live"
    assert C.rtsp_url({"brand": "tplink", "ip": "10.0.0.3"}, "sub") == "rtsp://10.0.0.3:554/stream2"
    assert C.BRANDS["foscam"]["rtsp_port"] == 88 and C.rtsp_url({"brand": "foscam", "ip": "10.0.0.4"}, "main") == "rtsp://10.0.0.4:88/videoMain"
    assert C.snapshot_url({"brand": "axis", "ip": "10.0.0.5", "channel": 2}) == "http://10.0.0.5/axis-cgi/jpg/image.cgi?camera=2"
    # XMeye: اسم المستخدم وكلمة السر جوّا الرابط — بالعرض والسجلات كلمة السر مخفية
    xm = {"brand": "xmeye", "ip": "10.0.0.6", "username": "admin"}
    assert "password=***" in C.rtsp_url(xm, "sub") and "p%40ss" in C.rtsp_url(xm, "sub", "p@ss")
    assert "p%40ss" not in C.redact(C.rtsp_url(xm, "sub", "p@ss"))
    # {s:عالية|خفيفة} جوّا القالب (اللي بيجيبه ONVIF)
    t = {"brand": "onvif", "ip": "10.0.0.7", "rtsp_port": 8554, "rtsp_tpl": "rtsp://{ip}:{port}/Streaming/Channels/10{s:1|2}?x=1"}
    assert C.rtsp_url(t, "main").endswith(":8554/Streaming/Channels/101?x=1") and C.rtsp_url(t, "sub").endswith("/102?x=1")
    # IPv6 بين قوسين
    assert C.rtsp_url({"brand": "hikvision", "ip": "fe80::1"}, "sub").startswith("rtsp://[fe80::1]:554/")


def test_validation_ip_with_port_and_onvif_without_link():
    from zkdesk import cameras as C
    r = _repo()
    with pytest.raises(ValueError, match="دون المنفذ"):
        C.save(r, ADMIN, {"name": "x", "ip": "192.168.1.5:8000"}, "p")
    with pytest.raises(ValueError, match="فحص الاتصال"):
        C.save(r, ADMIN, {"name": "x", "ip": "192.168.1.5", "brand": "onvif"}, "p")
    cid = C.save(r, ADMIN, {"name": "x", "ip": "192.168.1.5", "brand": "onvif", "rtsp_tpl": "rtsp://{ip}:{port}/a{s:1|2}"}, "p")
    assert C.get(r, ADMIN, cid)["brand"] == "onvif"


# ================================================================ مسار صورة بيدل على بث فيديو ما بيعلّق
def test_snapshot_on_endless_stream_returns(fake_mjpeg):
    from zkdesk import cameras as C
    cam = {"brand": "generic", "ip": fake_mjpeg["ip"], "http_port": fake_mjpeg["port"], "snap_path": "/mjpeg", "username": ""}
    res = {}
    th = threading.Thread(target=lambda: res.update(r=C.fetch_snapshot(cam, "", timeout=1.0)), daemon=True)
    t0 = time.monotonic(); th.start(); th.join(10)
    assert not th.is_alive(), "fetch_snapshot علّق على بث لا نهائي"
    assert time.monotonic() - t0 < 6
    code, body, _ct = C.http_get("http://%s:%d/mjpeg" % (fake_mjpeg["ip"], fake_mjpeg["port"]), "", "", timeout=1.0, limit=50000)
    assert code == 200 and len(body) <= 50000


# ================================================================ كلمة سر غلط: محاولة وحدة وبس
def test_bad_password_remembered_no_second_login(fake_hik):
    from zkdesk import cameras as C
    srv = fake_hik["server"]
    cam = {"brand": "hikvision", "ip": fake_hik["ip"], "http_port": fake_hik["port"], "rtsp_port": fake_hik["port"], "channel": 1,
           "username": fake_hik["user"]}
    r1 = C.test(cam, "wrong")
    assert r1["auth"] and not r1["ok"] and srv.failed_logins == 1
    r2 = C.test(cam, "wrong")                                                     # نفس الكلمة: ولا طلب للكاميرا
    assert r2["auth"] and srv.failed_logins == 1 and "رُفض اسم المستخدم" in r2["error"]
    assert C.fetch_snapshot(cam, "wrong")[0] is None and srv.failed_logins == 1
    assert C.auth_blocked(cam, "wrong") > 0 and not C.auth_blocked(cam, fake_hik["password"])
    r3 = C.test(cam, fake_hik["password"])                                        # كلمة جديدة صح: بتشتغل فوراً
    assert r3["ok"] and r3["image"] and not srv.locked


def test_live_window_skips_known_bad_password(monkeypatch):
    _app()
    from zkdesk import cameras as C
    from zkdesk.gui import camlive
    made = []
    monkeypatch.setattr(camlive, "RtspSource", lambda *a, **k: made.append(a) or (_ for _ in ()).throw(AssertionError("ما لازم يتصل")))
    monkeypatch.setattr(camlive, "multimedia_ok", lambda: True)
    cam = {"id": 5, "name": "باب", "brand": "hikvision", "ip": "192.0.2.50", "username": "admin", "channel": 1, "quality": "sub"}
    C.mark_bad_auth(cam, "bad")
    w = camlive.LiveWindow(None, ADMIN, {"id": 1, "name": "قسم"}, [cam], {5: "bad"})
    w._logged.add(5); w.start()
    assert w.src is None and not made and "رُفض اسم المستخدم" in w.view.msg
    w.close(); camlive.OPEN.clear()


# ================================================================ ONVIF
def test_onvif_setup_gets_links_model_and_snapshot(onvif):
    from zkdesk import camfind
    cam = {"brand": "onvif", "ip": "127.0.0.1", "http_port": onvif.port, "username": "admin"}
    ov = camfind.onvif_setup(cam, "Admin12345")
    assert ov["rtsp_tpl"] == "rtsp://{ip}:{port}/Streaming/Channels/10{s:1|2}?transportmode=unicast" and ov["rtsp_port"] == 554
    assert ov["model"] == "DS-2CD2143G2-I" and ov["manufacturer"] == "HIKVISION" and len(ov["profiles"]) == 2
    assert ov["snap_path"] == "http://{ip}/onvif-http/snapshot?Profile_1"          # منفذ 80 ≠ منفذ ONVIF → رابط كامل بـ {ip}
    assert "GetSystemDateAndTime" in onvif.calls and onvif.failed_logins == 0
    from zkdesk import cameras as C
    full = dict(cam, **{k: ov[k] for k in ("rtsp_tpl", "rtsp_port", "snap_path", "http_port")})
    assert C.rtsp_url(full, "main", "pw").endswith("@127.0.0.1:554/Streaming/Channels/101?transportmode=unicast")
    assert C.snapshot_url(full) == "http://127.0.0.1/onvif-http/snapshot?Profile_1"


def test_onvif_wrong_password_one_try_then_held(onvif):
    from zkdesk import camfind
    from zkdesk import cameras as C
    cam = {"brand": "onvif", "ip": "127.0.0.1", "http_port": onvif.port, "username": "admin"}
    with pytest.raises(camfind.OnvifAuth):
        camfind.onvif_setup(cam, "nope")
    assert onvif.failed_logins == 1
    res = C.test(cam, "nope")
    assert res["auth"] and onvif.failed_logins == 1


def test_test_connection_onvif_fills_links_and_grabs_snapshot(fake_hik):
    """ONVIF بيعطي رابط صورة على كاميرا Hikvision (منفذ تاني) — الفحص بيجيب الصورة والموديل."""
    from zkdesk import cameras as C
    snap = "http://127.0.0.1:%d/ISAPI/Streaming/channels/101/picture" % fake_hik["port"]
    with FakeOnvif(user=fake_hik["user"], password=fake_hik["password"], snapshot_uri=snap) as ov:
        cam = {"brand": "onvif", "ip": "127.0.0.1", "http_port": ov.port, "username": fake_hik["user"]}
        res = C.test(cam, fake_hik["password"])
    assert res["ok"] and res["image"] and res["onvif"]["rtsp_tpl"].startswith("rtsp://{ip}:{port}/")
    assert res["onvif"]["snap_path"] == "http://{ip}:%d/ISAPI/Streaming/channels/101/picture" % fake_hik["port"]
    assert res["model"] == "DS-2CD2143G2-I"


def test_to_template_variants():
    from zkdesk import camfind
    assert camfind.to_template("rtsp://1.2.3.4/cam/realmonitor?channel=1&subtype=0", "rtsp://1.2.3.4/cam/realmonitor?channel=1&subtype=1") == \
        ("rtsp://{ip}:{port}/cam/realmonitor?channel=1&subtype={s:0|1}", 554)
    assert camfind.to_template("rtsp://1.2.3.4:8554/profile1", "") == ("rtsp://{ip}:{port}/profile1", 8554)
    assert camfind.to_template("rtsp://1.2.3.4/a", "rtsp://1.2.3.4/a") == ("rtsp://{ip}:{port}/a", 554)
    assert camfind.snap_template("http://1.2.3.4/snap.jpg?x=1", 80) == "/snap.jpg?x=1"
    assert camfind.snap_template("https://1.2.3.4/snap.jpg", 80) == "https://{ip}/snap.jpg"


# ================================================================ الاكتشاف
def test_parse_probe_match_and_brand_words():
    from zkdesk import camfind
    xml = ('<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope" xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery">'
           '<e:Body><d:ProbeMatches><d:ProbeMatch><d:Scopes>onvif://www.onvif.org/name/Dahua%20IPC onvif://www.onvif.org/hardware/IPC-HFW2431S'
           '</d:Scopes><d:XAddrs>http://192.168.1.108/onvif/device_service http://[fe80::1]/onvif/device_service</d:XAddrs>'
           '</d:ProbeMatch></d:ProbeMatches></e:Body></e:Envelope>')
    m = camfind.parse_probe_match(xml.encode(), "192.168.1.108")
    assert m["ip"] == "192.168.1.108" and m["brand"] == "dahua" and m["hardware"] == "IPC-HFW2431S" and "192.168.1.108" in m["xaddr"]
    assert camfind.parse_probe_match(b"<bad", "1.1.1.1") is None
    assert camfind.guess_brand('Digest realm="Login to 4E0A2C"') == "dahua" and camfind.guess_brand("Server: App-webs/") == "hikvision"
    assert camfind.guess_brand("EZVIZ hikvision") == "ezviz" and camfind.guess_brand("nothing") == ""
    assert len(camfind.subnet_hosts("192.168.1.20")) == 253 and "192.168.1.20" not in camfind.subnet_hosts("192.168.1.20")


def test_discover_onvif_and_port_scan(onvif, fake_hik, monkeypatch):
    """WS-Discovery حقيقي (unicast على 127.0.0.1) + فحص منافذ: الكاميرا بتطلع بعنوانها وماركتها وموديلها ومنفذ ONVIF."""
    from zkdesk import camfind
    monkeypatch.setattr(camfind, "CAM_PORTS", camfind.CAM_PORTS | {fake_hik["port"]})
    found = camfind.discover(timeout=1.5, ifaces=["127.0.0.1"], hosts=["127.0.0.1"], ports=(fake_hik["port"],),
                             wsd_target=("127.0.0.1", onvif.udp_port))
    assert len(found) == 1
    f = found[0]
    assert f["ip"] == "127.0.0.1" and f["brand"] == "hikvision" and f["model"] == "DS-2CD2143G2-I" and f["source"] == "onvif"
    assert f["http_port"] == onvif.port and f["onvif"] == onvif.xaddr and fake_hik["port"] in f["ports"]


def test_discover_skips_hosts_without_camera_ports(monkeypatch):
    from zkdesk import camfind
    monkeypatch.setattr(camfind, "ws_discover", lambda *a, **k: {})
    monkeypatch.setattr(camfind, "scan", lambda hosts, ports: {"10.0.0.2": [8000], "10.0.0.3": [554, 8000], "10.0.0.4": [37777]})
    monkeypatch.setattr(camfind, "fingerprint", lambda ip, port=80, timeout=1.5: "")
    found = camfind.discover(timeout=0.1, hosts=["x"])
    assert [(f["ip"], f["brand"], f["rtsp_port"]) for f in found] == [("10.0.0.3", "hikvision", 554), ("10.0.0.4", "dahua", 554)]


# ================================================================ الشاشة
def _page(monkeypatch, found=None):
    _app()
    from zkdesk import camfind
    from zkdesk import cameras as C
    from zkdesk.gui import campage, pages
    monkeypatch.setattr(pages, "SYNC", True); monkeypatch.setattr(campage, "_FOUND", None)
    monkeypatch.setattr(C, "probe", lambda cams, **k: {c["id"]: True for c in cams})
    monkeypatch.setattr(camfind, "discover", lambda *a, **k: list(found or []))
    r = _repo()
    win = type("W", (), {"user": ADMIN})()
    pg = campage.CamerasPage(r, None, win)
    return r, pg


FOUND = [{"ip": "192.168.1.64", "brand": "hikvision", "label": "Hikvision", "model": "DS-2CD2143G2-I", "name": "", "rtsp_port": 554,
          "http_port": 80, "onvif": "http://192.168.1.64/onvif/device_service", "ports": [554, 8000], "source": "onvif"},
         {"ip": "192.168.1.70", "brand": "onvif", "label": "ONVIF", "model": "", "name": "IPC", "rtsp_port": 554, "http_port": 8899,
          "onvif": "http://192.168.1.70:8899/onvif/device_service", "ports": [554], "source": "onvif"}]


def test_page_lists_found_and_link_fills_form(monkeypatch):
    from zkdesk.gui.campage import FoundRow
    r, pg = _page(monkeypatch, FOUND)
    pg.discover(True)
    rows = pg.fw.findChildren(FoundRow)
    assert len(rows) == 2 and pg.found_n.text() == "2"
    pg.use_found(FOUND[1])
    assert pg.f_brand.currentData() == "onvif" and pg.f_ip.text() == "192.168.1.70" and pg.f_http.value() == 8899 and pg.adv.isVisibleTo(pg)
    pg.use_found(FOUND[0])
    assert pg.f_brand.currentData() == "hikvision" and pg.f_rtsp.value() == 554 and "Streaming/Channels" in pg.f_tpl.text()


def test_page_stale_test_result_not_saved_on_other_camera(monkeypatch):
    from PySide6.QtGui import QColor, QImage
    from zkdesk import cameras as C
    r, pg = _page(monkeypatch)
    a = C.save(r, ADMIN, {"name": "أ", "ip": "10.0.0.1", "brand": "hikvision"}, "p"); pg.refresh()
    img = QImage(64, 36, QImage.Format_RGB32); img.fill(QColor("#336699"))
    pg.edit(a); pg._test_img = img; pg._model = "MODEL-A"; pg._test_sig = pg._sig()           # كأنه فحص ناجح لـ «أ»
    pg.new()                                                                                    # كاميرا جديدة بلا فحص
    pg.f_name.setText("ب"); pg.f_ip.setText("10.0.0.2"); pg.f_pw.setText("x"); pg.save()
    b = max(c["id"] for c in C.list_all(r, ADMIN))
    assert C.get(r, ADMIN, b)["model"] == "" and b not in pg.thumbs
    pg.edit(a); pg._test_img = img; pg._model = "MODEL-A"; pg._test_sig = pg._sig()
    pg.f_ip.setText("10.0.0.9"); pg.f_pw.setText("x"); pg.save()                                # غيّر العنوان بعد الفحص → ما بينحفظ
    assert C.get(r, ADMIN, a)["model"] == ""


def test_page_test_refuses_stored_password_for_new_address(monkeypatch):
    from zkdesk import cameras as C
    from zkdesk.gui import campage
    said = []
    monkeypatch.setattr(campage, "say", lambda *a, **k: said.append(a[1]))
    called = []
    monkeypatch.setattr(C, "test", lambda cam, pw: called.append(pw) or {"ok": False, "rtsp": False, "image": None, "error": "x", "auth": False})
    r, pg = _page(monkeypatch)
    a = C.save(r, ADMIN, {"name": "أ", "ip": "10.0.0.1", "brand": "hikvision", "username": "admin"}, "secret-pw"); pg.refresh()
    pg.edit(a); pg.f_ip.setText("203.0.113.5"); pg.test()
    assert not called and said and "كلمة المرور" in said[-1]
    pg.edit(a); pg.test()                                                                       # نفس العنوان: بتنبعت المحفوظة
    assert called == ["secret-pw"]


def test_page_onvif_test_fills_advanced_fields(monkeypatch):
    from zkdesk import cameras as C
    r, pg = _page(monkeypatch)
    ov = {"rtsp_tpl": "rtsp://{ip}:{port}/live{s:0|1}", "rtsp_port": 8554, "snap_path": "/snap.jpg", "http_port": 8899, "model": "IPC-X"}
    monkeypatch.setattr(C, "test", lambda cam, pw: {"ok": True, "rtsp": False, "image": None, "error": "", "auth": False, "onvif": ov,
                                                   "model": "IPC-X", "ms": 5})
    pg.new(); pg.f_brand.setCurrentIndex(pg.f_brand.findData("onvif")); pg.f_name.setText("x"); pg.f_ip.setText("10.0.0.5"); pg.f_pw.setText("p")
    pg.test()
    assert pg.f_tpl.text() == ov["rtsp_tpl"] and pg.f_rtsp.value() == 8554 and pg.f_http.value() == 8899 and pg.f_snap.text() == "/snap.jpg"
    pg.save()
    c = C.list_all(r, ADMIN)[-1]
    assert c["rtsp_tpl"] == ov["rtsp_tpl"] and c["model"] == "IPC-X"


def test_rtsp_wrong_password_detected_from_qt_log(monkeypatch):
    """Qt بيقول «Could not open file» بس — الـ 401 من سجل FFmpeg بيتحوّل لرفض دخول (ولا محاولة تانية)."""
    from camkit.fixtures import rtsp_available
    ok, why = rtsp_available()
    if not ok:
        pytest.skip("fake RTSP unavailable: " + why)
    _app()
    from PySide6.QtCore import QCoreApplication
    from camkit.rtsp import FakeRtsp
    from zkdesk import cameras as C
    from zkdesk.gui import camlive
    if not camlive.multimedia_ok():
        pytest.skip("Qt Multimedia unavailable")
    with FakeRtsp() as r:
        info = r.info()
        cam = {"brand": "hikvision", "ip": "127.0.0.1", "rtsp_port": info["port"], "channel": 1, "username": info["user"]}
        src = camlive.RtspSource(C.rtsp_url(cam, "sub", "WRONG")); bad = []; got = []
        src.failed.connect(bad.append); src.frame.connect(got.append); src.start()
        t = time.time()
        while not (bad or got) and time.time() - t < 15:
            QCoreApplication.processEvents(); time.sleep(0.02)
        src.stop()
    assert bad and not got and C.auth_failed(bad[0])


def test_nightly_maintenance_event_in_english():
    """تقرير الصيانة الليلية بيظهر بـ«آخر الأحداث» — بالواجهة الإنجليزية ما يطلع ولا حرف عربي (كان يفشل لو الاختبار وقع بعد 02:30)."""
    import re
    from zkdesk import i18n
    for s in ("الصيانة الليلية: الفهارس الناقصة: أُنشئ 0 · الإحصائيات: محدّثة · سجل جودة الشبكة: حُذفت قياسات أقدم من 30 يوم (0) · المدة: 1 ثانية",
              "الصيانة الليلية: إعدادات الحماية والسرعة: 4 · ترتيب الفهارس: 2 · الإحصائيات: تعذّر · فحص السلامة الكامل: سليم ✔",
              "الصيانة الليلية تمت ✓"):
        en = i18n.T(s, "en")
        assert not re.search(r"[؀-ۿ]", en), en
