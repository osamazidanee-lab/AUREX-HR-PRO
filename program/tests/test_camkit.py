"""Self-tests for the fake-camera kit in tests/camkit (no app code involved)."""
import json
import os
import subprocess
import sys
import time
import xml.etree.ElementTree as ET

import pytest
import requests
from requests.auth import HTTPBasicAuth, HTTPDigestAuth

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from camkit import FakeHikvision, FakeMjpeg, FakeProvision  # noqa: E402
from camkit.fixtures import fake_dahua, fake_hik, fake_mjpeg, fake_provision, fake_rtsp  # noqa: E402,F401

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
JPEG_SOI = b"\xff\xd8"


def digest(cam, password=None):
    return HTTPDigestAuth(cam["user"], cam["password"] if password is None else password)


def get(url, auth=None, **kw):
    return requests.get(url, auth=auth, timeout=10, **kw)


# ---- Hikvision -----------------------------------------------------------------------------------------------
def test_hik_device_info_digest(fake_hik):
    r = get(fake_hik["urls"]["device_info"], digest(fake_hik))
    assert r.status_code == 200
    root = ET.fromstring(r.content)
    ns = {"h": FakeHikvision.NS}
    assert root.find("h:deviceName", ns).text == fake_hik["name"]
    assert root.find("h:serialNumber", ns).text == fake_hik["serial"]
    assert root.find("h:model", ns).text == fake_hik["model"]
    j = get(fake_hik["urls"]["device_info"] + "?format=json", digest(fake_hik)).json()
    assert j["DeviceInfo"]["serialNumber"] == fake_hik["serial"]


def test_hik_challenge_is_digest(fake_hik):
    r = get(fake_hik["urls"]["device_info"])
    assert r.status_code == 401
    assert r.headers["WWW-Authenticate"].startswith("Digest ")
    assert 'qop="auth"' in r.headers["WWW-Authenticate"]
    # Basic is not accepted by default (real Hikvision firmware defaults to digest only)
    assert get(fake_hik["urls"]["device_info"], HTTPBasicAuth(fake_hik["user"], fake_hik["password"])).status_code == 401


def test_hik_wrong_password_401(fake_hik):
    r = get(fake_hik["urls"]["device_info"], digest(fake_hik, "nope"))
    assert r.status_code == 401
    assert b"<lockStatus>unlock</lockStatus>" in r.content
    assert b"<retryLoginTime>4</retryLoginTime>" in r.content
    assert fake_hik["server"].failed_logins == 1


def test_hik_lockout_after_n_bad_logins(fake_hik):
    cam = fake_hik["server"]
    for _ in range(cam.lockout_after):
        assert get(fake_hik["urls"]["device_info"], digest(fake_hik, "bad")).status_code == 401
    assert cam.locked
    r = get(fake_hik["urls"]["device_info"], digest(fake_hik))          # right password, still locked
    assert r.status_code == 401
    assert b"<lockStatus>lock</lockStatus>" in r.content
    cam.reset_lockout()
    assert get(fake_hik["urls"]["device_info"], digest(fake_hik)).status_code == 200


def test_hik_success_resets_counter():
    with FakeHikvision(lockout_after=3) as cam:
        i = cam.info()
        url = i["urls"]["device_info"]
        for _ in range(2):
            get(url, digest(i, "bad"))
        assert get(url, digest(i)).status_code == 200
        assert cam.failed_logins == 0
        for _ in range(2):
            get(url, digest(i, "bad"))
        assert not cam.locked


def test_hik_lockout_expires():
    with FakeHikvision(lockout_after=1, lockout_seconds=0.5) as cam:
        i = cam.info()
        assert get(i["urls"]["device_info"], digest(i, "bad")).status_code == 401
        assert cam.locked
        time.sleep(0.7)
        assert get(i["urls"]["device_info"], digest(i)).status_code == 200


def test_hik_picture_frames_change(fake_hik):
    a = get(fake_hik["urls"]["snapshot_ch1"], digest(fake_hik))
    b = get(fake_hik["urls"]["snapshot_ch1"], digest(fake_hik))
    assert a.status_code == b.status_code == 200
    assert a.headers["Content-Type"] == "image/jpeg"
    assert a.content.startswith(JPEG_SOI) and b.content.startswith(JPEG_SOI)
    assert a.content != b.content
    from PIL import Image
    import io
    assert Image.open(io.BytesIO(a.content)).size == (640, 360)
    sub = get(fake_hik["urls"]["snapshot_ch2_sub"], digest(fake_hik))
    assert Image.open(io.BytesIO(sub.content)).size == (352, 288)


def test_hik_bad_channel_404(fake_hik):
    r = get(fake_hik["base_url"] + "/ISAPI/Streaming/channels/901/picture", digest(fake_hik))
    assert r.status_code == 404
    lst = get(fake_hik["urls"]["channels"], digest(fake_hik))
    assert lst.status_code == 200 and lst.content.count(b"<StreamingChannel>") == 4


# ---- Dahua ---------------------------------------------------------------------------------------------------
def test_dahua_magicbox(fake_dahua):
    r = get(fake_dahua["urls"]["device_type"], digest(fake_dahua))
    assert r.status_code == 200 and r.text.strip() == "type=%s" % fake_dahua["model"]
    info = dict(l.split("=", 1) for l in get(fake_dahua["urls"]["system_info"], digest(fake_dahua)).text.split())
    assert info["serialNumber"] == fake_dahua["serial"]
    assert get(fake_dahua["base_url"] + "/cgi-bin/magicBox.cgi?action=nope", digest(fake_dahua)).status_code == 400


def test_dahua_digest_and_wrong_password(fake_dahua):
    r = get(fake_dahua["urls"]["device_type"])
    assert r.status_code == 401 and 'realm="Login to %s"' % fake_dahua["serial"] in r.headers["WWW-Authenticate"]
    assert get(fake_dahua["urls"]["device_type"], digest(fake_dahua, "bad")).status_code == 401


def test_dahua_lockout(fake_dahua):
    for _ in range(5):
        get(fake_dahua["urls"]["device_type"], digest(fake_dahua, "bad"))
    assert fake_dahua["server"].locked
    assert get(fake_dahua["urls"]["device_type"], digest(fake_dahua)).status_code == 401


def test_dahua_snapshot(fake_dahua):
    a = get(fake_dahua["urls"]["snapshot_ch2"], digest(fake_dahua))
    b = get(fake_dahua["urls"]["snapshot_ch2"], digest(fake_dahua))
    assert a.status_code == 200 and a.content.startswith(JPEG_SOI) and a.content != b.content
    assert get(fake_dahua["base_url"] + "/cgi-bin/snapshot.cgi?channel=9", digest(fake_dahua)).status_code == 400


# ---- Provision-ISR -------------------------------------------------------------------------------------------
def test_provision_snapshot(fake_provision):
    r = get(fake_provision["urls"]["snapshot_ch1"], digest(fake_provision))
    assert r.status_code == 200 and r.content.startswith(JPEG_SOI)
    assert get(fake_provision["urls"]["snapshot_ch1"], digest(fake_provision, "x")).status_code == 401
    for k, u in fake_provision["urls"].items():
        assert get(u, digest(fake_provision)).status_code == 200, k


def test_provision_custom_path_and_basic():
    with FakeProvision(snapshot_paths=["/snap.jpg"], auth="basic") as cam:
        i = cam.info()
        assert list(i["urls"]) == ["snapshot_ch1"]
        r = get(i["base_url"] + "/snap.jpg", HTTPBasicAuth(i["user"], i["password"]))
        assert r.status_code == 200 and r.content.startswith(JPEG_SOI)
        assert get(i["base_url"] + "/snap.jpg/1", HTTPBasicAuth(i["user"], i["password"])).status_code == 200
        assert get(i["base_url"] + "/GetSnapshot", HTTPBasicAuth(i["user"], i["password"])).status_code == 404


# ---- MJPEG ---------------------------------------------------------------------------------------------------
def _read_parts(resp, n):
    boundary = resp.headers["Content-Type"].split("boundary=")[1].encode()
    raw = resp.raw
    parts = []
    while len(parts) < n:
        line = raw.readline()
        if not line:
            break
        if line.strip() != b"--" + boundary:
            continue
        headers = {}
        while True:
            hl = raw.readline().strip()
            if not hl:
                break
            k, _, v = hl.decode().partition(":")
            headers[k.strip().lower()] = v.strip()
        parts.append((headers, raw.read(int(headers["content-length"]))))
    return parts


def test_mjpeg_parts_change(fake_mjpeg):
    r = requests.get(fake_mjpeg["urls"]["stream"] + "?frames=3", stream=True, timeout=10)
    assert r.status_code == 200
    assert r.headers["Content-Type"].startswith("multipart/x-mixed-replace")
    parts = _read_parts(r, 3)
    assert len(parts) == 3
    for h, body in parts:
        assert h["content-type"] == "image/jpeg" and body.startswith(JPEG_SOI) and body.endswith(b"\xff\xd9")
    assert len({b for _, b in parts}) == 3
    r.close()
    s = get(fake_mjpeg["urls"]["snapshot"])
    assert s.status_code == 200 and s.content.startswith(JPEG_SOI)


def test_mjpeg_endless_stream_stops_with_server():
    cam = FakeMjpeg(fps=20, auth="digest").start()
    i = cam.info()
    assert get(i["urls"]["stream"]).status_code == 401
    r = requests.get(i["urls"]["stream"], auth=digest(i), stream=True, timeout=10)
    assert len(_read_parts(r, 2)) == 2
    t = time.time()
    cam.stop()
    assert time.time() - t < 5
    r.close()


# ---- RTSP ----------------------------------------------------------------------------------------------------
def _ffprobe(url):
    return subprocess.run(["ffprobe", "-v", "error", "-rtsp_transport", "tcp", "-show_entries",
                           "stream=codec_name,width,height", "-of", "json", url],
                          capture_output=True, text=True, timeout=30)


def test_rtsp_streams(fake_rtsp):
    import shutil
    if not shutil.which("ffprobe"):
        pytest.skip("ffprobe not on PATH")
    want = {"/Streaming/Channels/101": (1280, 720), "/Streaming/Channels/102": (640, 360),
            "/cam/realmonitor?channel=1&subtype=1": (640, 360)}
    for path, (w, h) in want.items():
        r = _ffprobe(fake_rtsp["urls"][path])
        assert r.returncode == 0, r.stderr
        s = json.loads(r.stdout)["streams"][0]
        assert (s["codec_name"], s["width"], s["height"]) == ("h264", w, h), path


def test_rtsp_auth(fake_rtsp):
    import shutil
    if not shutil.which("ffprobe"):
        pytest.skip("ffprobe not on PATH")
    url = fake_rtsp["urls_no_auth"]["/Streaming/Channels/102"]
    r = _ffprobe(url.replace("rtsp://", "rtsp://%s:wrong@" % fake_rtsp["user"]))
    assert r.returncode != 0 and "401" in r.stderr
    assert _ffprobe(url).returncode != 0
    assert _ffprobe(fake_rtsp["urls_no_auth"]["/Streaming/Channels/102"].replace("102", "999")
                    .replace("rtsp://", "rtsp://%s:%s@" % (fake_rtsp["user"], fake_rtsp["password"]))).returncode != 0


def test_rtsp_frames_change(fake_rtsp, tmp_path):
    out = str(tmp_path / "f%02d.png")
    r = subprocess.run(["ffmpeg", "-v", "error", "-rtsp_transport", "tcp", "-i",
                        fake_rtsp["urls"]["/Streaming/Channels/102"], "-vf", "fps=2", "-frames:v", "3", out],
                       capture_output=True, text=True, timeout=40)
    assert r.returncode == 0, r.stderr
    frames = sorted(tmp_path.glob("f*.png"))
    assert len(frames) == 3
    assert len({f.read_bytes() for f in frames}) == 3


def _qt_multimedia():
    try:
        import PySide6.QtMultimedia  # noqa: F401
        return True
    except Exception:
        return False


@pytest.mark.skipif(not _qt_multimedia(), reason="PySide6.QtMultimedia not available")
def test_rtsp_qmediaplayer_headless(fake_rtsp, tmp_path):
    """QMediaPlayer (FFmpeg backend) plays the fake RTSP sub-stream headless and delivers frames to QVideoSink."""
    png = str(tmp_path / "qt.png")
    env = dict(os.environ, QT_QPA_PLATFORM="offscreen", PYTHONPATH=TESTS_DIR)
    r = subprocess.run([sys.executable, "-m", "camkit.qt_probe", fake_rtsp["urls"]["/Streaming/Channels/102"],
                        "--frames", "5", "--timeout", "25", "--save", png],
                       capture_output=True, text=True, timeout=60, env=env, cwd=TESTS_DIR)
    lines = [l for l in r.stdout.splitlines() if l.startswith("{")]
    assert lines, r.stdout + r.stderr
    res = json.loads(lines[-1])
    assert res["ok"], res
    assert res["size"] == [640, 360]
    assert os.path.getsize(png) > 1000
