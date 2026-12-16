# camkit: fake IP cameras for testing

camkit emulates the IP cameras the camera feature talks to, so you can test without real hardware. It does not
import or change any app code.

| Fake | Class | Emulates | Auth (default) |
|---|---|---|---|
| Hikvision | `FakeHikvision` | ISAPI: `/ISAPI/System/deviceInfo` (XML, or JSON with `?format=json`), `/ISAPI/System/time`, `/ISAPI/Streaming/channels`, `/ISAPI/Streaming/channels/<id>/picture` (`101` = ch1 main, `102` = ch1 sub, `201` = ch2 main, ...) | Digest, lockout after N bad logins (`<userCheck>` XML with `lockStatus`/`retryLoginTime`) |
| Dahua | `FakeDahua` | `/cgi-bin/magicBox.cgi?action=getDeviceType` / `getSystemInfo` / `getSerialNo` / `getMachineName` / `getSoftwareVersion` / `getHardwareVersion`, `/cgi-bin/snapshot.cgi?channel=N[&subtype=1]` | Digest (realm `Login to <serial>`), optional lockout |
| Provision-ISR | `FakeProvision` | JPEG snapshot on configurable paths (default `/GetSnapshot`, `/cgi-bin/snapshot.cgi`, `/onvifsnapshot/media_service/snapshot`; `?channel=N` or `/N`) | Digest |
| Generic MJPEG | `FakeMjpeg` | `/mjpeg` (also `/video.mjpg`, `/mjpg/video.mjpg`) as `multipart/x-mixed-replace`, `/snapshot.jpg`; `?frames=N` ends the stream after N parts | none |
| RTSP | `FakeRtsp` | H.264 test pattern on `/Streaming/Channels/101` (1280x720), `/Streaming/Channels/102` (640x360), `/cam/realmonitor?channel=1&subtype=0` and `subtype=1` | Digest |

**Provision-ISR paths are not verified.** They were not checked against a real Provision-ISR device or its
documentation. When the real path is known, pass `snapshot_paths=[...]` (or `--provision-path` on the CLI).

Each JPEG is made when it is requested (Pillow). It shows the camera name, channel/stream, a timestamp in
milliseconds, a frame counter and a moving yellow bar, so no two frames are the same. RTSP frames show the camera
name, path and the local time, drawn by ffmpeg.

Default credentials: `admin` / `Admin12345`. Servers bind to `127.0.0.1` on a random free port unless you set
`host` / `port`.

## Requirements

* HTTP fakes need only Python and Pillow.
* `FakeRtsp` also needs the `ffmpeg` binary with the libx264 encoder, either on PATH or set in `CAMKIT_FFMPEG`.
  It does not need mediamtx: the RTSP server is plain Python (RTP over TCP interleaved). `rtsp_available()` tells
  you whether it can run, and the `fake_rtsp` fixture skips the test when it cannot.
  UDP `SETUP` gets `461 Unsupported Transport`. FFmpeg-based clients, including QMediaPlayer, then retry over TCP
  on their own and log a harmless `method SETUP failed: 461` line. Use `-rtsp_transport tcp` to avoid it.

## In pytest

```python
from camkit.fixtures import fake_hik, fake_dahua, fake_provision, fake_mjpeg, fake_rtsp  # noqa: F401
import requests
from requests.auth import HTTPDigestAuth

def test_my_camera_code(fake_hik):
    url = fake_hik["urls"]["snapshot_ch1"]
    r = requests.get(url, auth=HTTPDigestAuth(fake_hik["user"], fake_hik["password"]))
    assert r.content.startswith(b"\xff\xd8")
```

(`program/tests` is on `sys.path` under pytest, so `import camkit` works from any test module there.)

Every fixture yields a dict:

```python
{
  "brand": "hikvision" | "dahua" | "provision" | "mjpeg" | "rtsp",
  "name": "Hik-Gate", "ip": "127.0.0.1", "port": 41234,
  "user": "admin", "password": "Admin12345", "auth": "digest",
  "urls": {...},                 # see below
  "server": <the live Fake* object>,  # e.g. server.failed_logins, server.locked, server.reset_lockout(), server.requests
  # HTTP fakes only:
  "channels": 2, "serial": "...", "model": "...", "base_url": "http://127.0.0.1:41234",
  # fake_rtsp only:
  "urls_no_auth": {...},
}
```

| Fixture | Scope | Settings | `urls` keys |
|---|---|---|---|
| `fake_hik` | function | 2 channels, lockout after 5 bad logins | `device_info`, `channels`, `snapshot_ch1`, `snapshot_ch1_sub`, `snapshot_ch2`, `snapshot_ch2_sub` |
| `fake_dahua` | function | 2 channels, lockout after 5 | `device_type`, `system_info`, `snapshot_ch1`, `snapshot_ch2` |
| `fake_provision` | function | 1 channel | `snapshot_ch1`, `snapshot_ch1_alt1`, `snapshot_ch1_alt2` |
| `fake_mjpeg` | function | 5 fps, no auth | `stream`, `snapshot` |
| `fake_rtsp` | module | Digest | `/Streaming/Channels/101`, `/Streaming/Channels/102`, `/cam/realmonitor?channel=1&subtype=0`, `/cam/realmonitor?channel=1&subtype=1`. The values are full `rtsp://user:pass@ip:port/...` URLs |

To use other settings, create the fake yourself:

```python
from camkit import FakeHikvision, FakeProvision, FakeRtsp
with FakeHikvision(channels=4, lockout_after=3, lockout_seconds=2, auth="digest+basic") as cam:
    info = cam.info()
with FakeRtsp(streams={"/live/ch0": (640, 360, 10)}, auth="none") as rtsp:
    url = rtsp.url("/live/ch0")
```

A bad-login lockout counts only requests that carry a wrong `Authorization` header. A request with no header (the
first step of the Digest handshake) does not count. A correct login resets the counter. While a camera is locked,
it rejects even the correct password until `lockout_seconds` has passed or you call `reset_lockout()`.

## Headless playback check (QMediaPlayer)

`python -m camkit.qt_probe <url> [--frames 5] [--timeout 20] [--save frame.png]` (run from `program/tests`)
plays a URL with PySide6 `QMediaPlayer` and a `QVideoSink`, with `QT_QPA_PLATFORM=offscreen`. It prints one JSON
line. On Linux with PySide6 6.12.1 and the FFmpeg backend, it played both RTSP streams (with Digest credentials in
the URL) and the MJPEG stream. 5 frames arrived in about 3 to 4 s for RTSP and under 1 s for MJPEG.
`test_rtsp_qmediaplayer_headless` checks this.

## Manual testing: `tools/fake_cameras.py`

Run from `program/`:

```
python tools/fake_cameras.py                                   # 1 of each + RTSP when ffmpeg is present
python tools/fake_cameras.py --hik 3 --dahua 2 --base-port 18080 --json cams.json
python tools/fake_cameras.py --host 0.0.0.0 --base-port 18080   # reachable from other PCs (open the firewall)
python tools/fake_cameras.py --distinct-ips --http-port 8080    # Hik-1 on 127.0.0.10:8080, Hik-2 on 127.0.0.11:8080 ...
python tools/fake_cameras.py --channels 4 --lockout 3 --lockout-seconds 30 --rtsp-port 8554
python tools/fake_cameras.py --provision-path /real/path/from/manual.jpg
```

The script prints every camera with its IP, port, auth mode and URLs, and writes the same list to a JSON file if
you pass `--json`. Then add the cameras in the app with those IPs, ports and credentials. Stop with Ctrl+C.

* `--distinct-ips` works on Linux and Windows, where all of `127.0.0.0/8` is loopback. On macOS you must first add
  an alias, for example `sudo ifconfig lo0 alias 127.0.0.10`.
* Ports below 1024, such as `--http-port 80`, need admin/root rights on Linux.
* Run `--help` to see every option.

## Self-tests

```
cd program
python -m pytest tests/test_camkit.py -q
```
