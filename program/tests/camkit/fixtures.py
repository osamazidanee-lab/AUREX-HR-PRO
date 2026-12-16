"""pytest fixtures for the fake cameras.

Use them from any test module under program/tests (the tests folder is on sys.path under pytest):

    from camkit.fixtures import fake_hik, fake_dahua, fake_provision, fake_mjpeg, fake_rtsp  # noqa: F401

    def test_snapshot(fake_hik):
        r = requests.get(fake_hik["urls"]["snapshot_ch1"],
                         auth=HTTPDigestAuth(fake_hik["user"], fake_hik["password"]))

Every fixture yields a dict:
    brand, name, ip, port, user, password, auth, urls (dict), server (the live Fake* object)
HTTP fakes also carry: channels, serial, model, base_url.  fake_rtsp also carries urls_no_auth.

HTTP fixtures are function-scoped (fresh server, fresh lockout counter per test). fake_rtsp is module-scoped
(ffmpeg start-up costs ~1 s per stream) and skips the test when ffmpeg/libx264 is missing.
For custom settings build the server directly, e.g. ``with FakeHikvision(channels=4, lockout_after=3) as cam:``.
"""
import pytest

from .http_cams import FakeDahua, FakeHikvision, FakeMjpeg, FakeProvision
from .rtsp import FakeRtsp, rtsp_available


def _serve(cam):
    cam.start()
    try:
        yield cam.info()
    finally:
        cam.stop()


@pytest.fixture
def fake_hik():
    """Hikvision ISAPI camera, Digest auth, 2 channels, locks out after 5 bad logins (for 1800 s)."""
    yield from _serve(FakeHikvision(name="Hik-Gate", channels=2, lockout_after=5))


@pytest.fixture
def fake_dahua():
    """Dahua CGI camera, Digest auth, 2 channels, locks out after 5 bad logins."""
    yield from _serve(FakeDahua(name="Dahua-Hall", channels=2, lockout_after=5))


@pytest.fixture
def fake_provision():
    """Provision-ISR snapshot camera, Digest auth (paths: FakeProvision.DEFAULT_SNAPSHOT_PATHS)."""
    yield from _serve(FakeProvision(name="Provision-Door"))


@pytest.fixture
def fake_mjpeg():
    """Generic MJPEG camera, no auth, 5 fps."""
    yield from _serve(FakeMjpeg(name="MJPEG-Yard", fps=5))


@pytest.fixture(scope="module")
def fake_rtsp():
    """RTSP camera (Digest auth) serving H.264 test patterns on Hikvision-style /Streaming/Channels/101|102 and
    Dahua-style /cam/realmonitor?channel=1&subtype=0|1. Skips when ffmpeg+libx264 are unavailable."""
    ok, why = rtsp_available()
    if not ok:
        pytest.skip("fake RTSP unavailable: " + why)
    srv = FakeRtsp(name="RTSP-Cam")
    try:
        srv.start()
    except RuntimeError as e:
        pytest.skip("fake RTSP failed to start: %s" % e)
    try:
        yield srv.info()
    finally:
        srv.stop()
