"""Fake HTTP IP cameras (stdlib http.server, one thread per server, random free port by default).

    cam = FakeHikvision(name="Gate", channels=2, lockout_after=5).start()
    ... cam.base_url, cam.info() ...
    cam.stop()          # or: with FakeHikvision() as cam: ...
"""
import datetime as _dt
import json
import threading
import time
import uuid
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

from .digest import Authenticator
from .frames import make_jpeg

DEFAULT_USER = "admin"
DEFAULT_PASSWORD = "Admin12345"


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "camkit"
    cam = None                                   # set per server via subclass

    def log_message(self, fmt, *args):           # keep test output clean
        if self.cam.verbose:
            BaseHTTPRequestHandler.log_message(self, fmt, *args)

    def do_GET(self):
        self.cam._dispatch(self, "GET")

    def do_POST(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.body = self.rfile.read(n) if n else b""
        self.cam._dispatch(self, "POST")

    def do_PUT(self):
        n = int(self.headers.get("Content-Length") or 0)
        self.body = self.rfile.read(n) if n else b""
        self.cam._dispatch(self, "PUT")


class FakeHttpCamera:
    """Base class: auth (Digest/Basic/none), bad-login lockout, request log, start/stop."""
    brand = "generic"
    model = "CAMKIT-1"
    default_auth = "digest"

    def __init__(self, name=None, host="127.0.0.1", port=0, user=DEFAULT_USER, password=DEFAULT_PASSWORD,
                 channels=1, auth=None, lockout_after=None, lockout_seconds=1800, size=(640, 360),
                 sub_size=(352, 288), realm=None, serial=None, verbose=False):
        self.name = name or "%s-cam" % self.brand
        self.host, self._want_port = host, port
        self.user, self.password = user, password
        self.channels = int(channels)
        self.size, self.sub_size = tuple(size), tuple(sub_size)
        self.serial = serial or (self.model.replace("-", "") + uuid.uuid4().hex[:10].upper())
        self.auth = Authenticator(realm or self.default_realm(), user, password, mode=auth or self.default_auth)
        self.lockout_after, self.lockout_seconds = lockout_after, lockout_seconds
        self.failed_logins = 0
        self.locked_until = 0.0
        self.requests = []                        # (method, path, status)
        self.verbose = verbose
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._httpd = self._thread = None

    # ---- lifecycle -------------------------------------------------------------------------------------------
    def default_realm(self):
        return "camkit"

    def start(self):
        handler = type("H_" + self.brand, (_Handler,), {"cam": self})
        self._httpd = _Server((self.host, self._want_port), handler)
        self._stop.clear()
        self._thread = threading.Thread(target=self._httpd.serve_forever, kwargs={"poll_interval": 0.1},
                                        name="camkit-%s-%s" % (self.brand, self.port), daemon=True)
        self._thread.start()
        return self

    def stop(self):
        self._stop.set()
        if self._httpd is not None:
            self._httpd.shutdown()
            self._httpd.server_close()
            self._thread.join(5)
            self._httpd = None

    def __enter__(self):
        return self.start() if self._httpd is None else self

    def __exit__(self, *exc):
        self.stop()

    @property
    def port(self):
        return self._httpd.server_address[1] if self._httpd else self._want_port

    @property
    def base_url(self):
        return "http://%s:%d" % (self.host, self.port)

    @property
    def locked(self):
        return time.time() < self.locked_until

    def reset_lockout(self):
        with self._lock:
            self.failed_logins, self.locked_until = 0, 0.0

    def urls(self):
        return {}

    def info(self):
        """Plain dict for fixtures/CLI."""
        return {"brand": self.brand, "name": self.name, "ip": self.host, "port": self.port, "user": self.user,
                "password": self.password, "auth": self.auth.mode, "channels": self.channels,
                "serial": self.serial, "model": self.model, "base_url": self.base_url, "urls": self.urls(),
                "server": self}

    # ---- plumbing --------------------------------------------------------------------------------------------
    def _send(self, h, status, body=b"", ctype="text/plain", headers=None):
        if isinstance(body, str):
            body = body.encode("utf-8")
        h.send_response(status)
        h.send_header("Content-Type", ctype)
        h.send_header("Content-Length", str(len(body)))
        for k, v in (headers or {}).items():
            h.send_header(k, v)
        h.end_headers()
        if h.command != "HEAD":
            h.wfile.write(body)
        with self._lock:
            self.requests.append((h.command, h.path, status))

    def _authorized(self, h, method):
        """Return True, or send the 401 (challenge / failed login / locked) and return False."""
        if self.auth.mode == "none":
            return True
        hdr = h.headers.get("Authorization")
        with self._lock:
            if self.locked:
                locked = True
            else:
                locked = False
                if hdr is None:
                    ok = None                      # first leg of the digest handshake: not a failed login
                elif self.auth.check(method, hdr):
                    ok = True
                    self.failed_logins = 0
                else:
                    ok = False
                    self.failed_logins += 1
                    if self.lockout_after and self.failed_logins >= self.lockout_after:
                        self.locked_until = time.time() + self.lockout_seconds
                        locked = True
        if locked:
            body, ctype = self.locked_body()
            self._send(h, 401, body, ctype, {"WWW-Authenticate": self.auth.challenge()})
            return False
        if ok:
            return True
        body, ctype = self.unauthorized_body()
        self._send(h, 401, body, ctype, {"WWW-Authenticate": self.auth.challenge()})
        return False

    def unauthorized_body(self):
        return "Unauthorized\r\n", "text/plain"

    def locked_body(self):
        return "Locked\r\n", "text/plain"

    def _dispatch(self, h, method):
        try:
            if not self._authorized(h, method):
                return
            u = urlsplit(h.path)
            q = {k: v[-1] for k, v in parse_qs(u.query).items()}
            if not self.route(h, method, u.path, q):
                self._send(h, 404, "Not Found\r\n")
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
            pass

    def route(self, h, method, path, q):            # override; return False for 404
        return False

    def jpeg(self, channel, stream="main"):
        size = self.sub_size if stream == "sub" else self.size
        return make_jpeg(self.name, channel, stream, size)


# =============================================================================================================
class FakeHikvision(FakeHttpCamera):
    """Hikvision ISAPI: /ISAPI/System/deviceInfo, /ISAPI/Streaming/channels[/<id>/picture]. Channel ids follow
    Hikvision's <channel><stream> scheme: 101 = ch1 main, 102 = ch1 sub, 201 = ch2 main ... (1, 2 also accepted)."""
    brand = "hikvision"
    model = "DS-2CD2043G2-I"
    NS = "http://www.hikvision.com/ver20/XMLSchema"

    def default_realm(self):
        return "DS-2CD2043G2-I"  # real devices use the model / "IP Camera" style realm

    def __init__(self, *a, firmware="V5.7.3", mac="44:19:b6:00:00:01", **kw):
        super().__init__(*a, **kw)
        self.firmware, self.mac = firmware, mac
        self.device_id = str(uuid.uuid4())

    def urls(self):
        b = self.base_url
        u = {"device_info": b + "/ISAPI/System/deviceInfo", "channels": b + "/ISAPI/Streaming/channels"}
        for c in range(1, self.channels + 1):
            u["snapshot_ch%d" % c] = "%s/ISAPI/Streaming/channels/%d01/picture" % (b, c)
            u["snapshot_ch%d_sub" % c] = "%s/ISAPI/Streaming/channels/%d02/picture" % (b, c)
        return u

    def _status_xml(self, code, text, sub):
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<ResponseStatus version="2.0" xmlns="%s">\n'
                "<requestURL></requestURL>\n<statusCode>%d</statusCode>\n<statusString>%s</statusString>\n"
                "<subStatusCode>%s</subStatusCode>\n</ResponseStatus>\n" % (self.NS, code, text, sub))

    def _user_check(self, lock):
        remaining = 0 if lock else max(0, (self.lockout_after or 0) - self.failed_logins)
        unlock = max(0, int(self.locked_until - time.time())) if lock else 0
        return ('<?xml version="1.0" encoding="UTF-8"?>\n<userCheck>\n<statusValue>401</statusValue>\n'
                "<statusString>Unauthorized</statusString>\n<isDefaultPassword>false</isDefaultPassword>\n"
                "<isRiskPassword>false</isRiskPassword>\n<isActivated>true</isActivated>\n"
                "<lockStatus>%s</lockStatus>\n<unlockTime>%d</unlockTime>\n<retryLoginTime>%d</retryLoginTime>\n"
                "</userCheck>\n" % ("lock" if lock else "unlock", unlock, remaining)), "application/xml"

    def unauthorized_body(self):
        return self._user_check(False)

    def locked_body(self):
        return self._user_check(True)

    def device_info(self):
        return {"deviceName": self.name, "deviceID": self.device_id, "model": self.model,
                "serialNumber": self.serial, "macAddress": self.mac, "firmwareVersion": self.firmware,
                "firmwareReleasedDate": "build 220112", "encoderVersion": "V7.3",
                "encoderReleasedDate": "build 220112", "deviceType": "IPCamera" if self.channels == 1 else "NVR",
                "telecontrolID": "88", "videoInputNums" if self.channels > 1 else "videoInputNum": str(self.channels)}

    def route(self, h, method, path, q):
        p = path.rstrip("/")
        pl = p.lower()
        if pl == "/isapi/system/deviceinfo" and method == "GET":
            di = self.device_info()
            if q.get("format") == "json":
                self._send(h, 200, json.dumps({"DeviceInfo": di}), "application/json")
            else:
                inner = "".join("<%s>%s</%s>\n" % (k, v, k) for k, v in di.items())
                self._send(h, 200, '<?xml version="1.0" encoding="UTF-8"?>\n<DeviceInfo version="2.0" '
                                   'xmlns="%s">\n%s</DeviceInfo>\n' % (self.NS, inner), "application/xml")
            return True
        if pl == "/isapi/system/time" and method == "GET":
            now = _dt.datetime.now().astimezone().isoformat(timespec="seconds")
            self._send(h, 200, '<?xml version="1.0" encoding="UTF-8"?>\n<Time version="2.0" xmlns="%s">'
                               "<timeMode>manual</timeMode><localTime>%s</localTime></Time>\n" % (self.NS, now),
                       "application/xml")
            return True
        if pl == "/isapi/streaming/channels" and method == "GET":
            items = []
            for c in range(1, self.channels + 1):
                for s, (w, hh) in ((1, self.size), (2, self.sub_size)):
                    items.append("<StreamingChannel><id>%d0%d</id><channelName>%s</channelName><enabled>true"
                                 "</enabled><Video><videoCodecType>H.264</videoCodecType><videoResolutionWidth>%d"
                                 "</videoResolutionWidth><videoResolutionHeight>%d</videoResolutionHeight></Video>"
                                 "</StreamingChannel>" % (c, s, self.name, w, hh))
            self._send(h, 200, '<?xml version="1.0" encoding="UTF-8"?>\n<StreamingChannelList version="2.0" '
                               'xmlns="%s">%s</StreamingChannelList>\n' % (self.NS, "".join(items)),
                       "application/xml")
            return True
        parts = pl.split("/")
        # /isapi/streaming/channels/<id>/picture
        if len(parts) == 6 and parts[1:4] == ["isapi", "streaming", "channels"] and parts[5] == "picture":
            try:
                cid = int(parts[4])
            except ValueError:
                cid = -1
            ch, st = (cid // 100, cid % 100) if cid >= 100 else (cid, 1)
            if not (1 <= ch <= self.channels) or st not in (1, 2, 3):
                self._send(h, 404, self._status_xml(4, "Invalid Operation", "invalidID"), "application/xml")
                return True
            self._send(h, 200, self.jpeg(ch, "main" if st == 1 else "sub"), "image/jpeg")
            return True
        if pl.startswith("/isapi/"):
            self._send(h, 404, self._status_xml(4, "Invalid Operation", "notSupport"), "application/xml")
            return True
        return False


# =============================================================================================================
class FakeDahua(FakeHttpCamera):
    """Dahua CGI: /cgi-bin/magicBox.cgi?action=getDeviceType|getSystemInfo|getSerialNo|getSoftwareVersion|
    getMachineName and /cgi-bin/snapshot.cgi?channel=N (1-based; subtype=1 gives the small sub-stream picture)."""
    brand = "dahua"
    model = "IPC-HFW2431S-S-S2"

    def default_realm(self):
        return "Login to %s" % self.serial

    def urls(self):
        b = self.base_url
        u = {"device_type": b + "/cgi-bin/magicBox.cgi?action=getDeviceType",
             "system_info": b + "/cgi-bin/magicBox.cgi?action=getSystemInfo"}
        for c in range(1, self.channels + 1):
            u["snapshot_ch%d" % c] = "%s/cgi-bin/snapshot.cgi?channel=%d" % (b, c)
        return u

    def route(self, h, method, path, q):
        if path == "/cgi-bin/magicBox.cgi":
            a = q.get("action", "")
            txt = {"getDeviceType": "type=%s\r\n" % self.model,
                   "getSystemInfo": ("appAutoStart=true\r\ndeviceType=%s\r\nhardwareVersion=1.00\r\n"
                                     "processor=S3LM\r\nserialNumber=%s\r\nupdateSerial=IPC-HFW2431S-S-S2\r\n"
                                     % (self.model, self.serial)),
                   "getSerialNo": "sn=%s\r\n" % self.serial,
                   "getMachineName": "name=%s\r\n" % self.name,
                   "getSoftwareVersion": "version=2.800.0000000.25.R,build:2021-06-10\r\n",
                   "getHardwareVersion": "version=1.00\r\n"}.get(a)
            if txt is None:
                self._send(h, 400, "Error\r\nBad Request!\r\n")
            else:
                self._send(h, 200, txt)
            return True
        if path == "/cgi-bin/snapshot.cgi":
            try:
                ch = int(q.get("channel", "1"))
            except ValueError:
                ch = -1
            if not (1 <= ch <= self.channels):
                self._send(h, 400, "Error\r\nBad Request!\r\n")
                return True
            self._send(h, 200, self.jpeg(ch, "sub" if q.get("subtype") == "1" else "main"), "image/jpeg")
            return True
        return False


# =============================================================================================================
class FakeProvision(FakeHttpCamera):
    """Provision-ISR snapshot endpoint. The exact path differs by model/firmware and was NOT verified against a real
    device, so the paths are configurable (``snapshot_paths``). Each path answers JPEG; ``?channel=N`` (or a
    trailing ``/N`` segment) picks the channel, default 1."""
    brand = "provision"
    model = "I4-340IPS"
    DEFAULT_SNAPSHOT_PATHS = ("/GetSnapshot", "/cgi-bin/snapshot.cgi", "/onvifsnapshot/media_service/snapshot")

    def __init__(self, *a, snapshot_paths=None, **kw):
        super().__init__(*a, **kw)
        self.snapshot_paths = tuple(snapshot_paths or self.DEFAULT_SNAPSHOT_PATHS)

    def urls(self):
        b = self.base_url
        u = {}
        for i, p in enumerate(self.snapshot_paths):
            for c in range(1, self.channels + 1):
                key = "snapshot_ch%d" % c if i == 0 else "snapshot_ch%d_alt%d" % (c, i)
                u[key] = "%s%s?channel=%d" % (b, p, c)
        return u

    def route(self, h, method, path, q):
        for p in self.snapshot_paths:
            ch = None
            if path == p:
                ch = q.get("channel", "1")
            elif path.startswith(p + "/"):
                ch = path[len(p) + 1:]
            if ch is not None:
                try:
                    ch = int(ch)
                except ValueError:
                    ch = -1
                if not (1 <= ch <= self.channels):
                    self._send(h, 404, "Not Found\r\n")
                    return True
                self._send(h, 200, self.jpeg(ch), "image/jpeg")
                return True
        return False


# =============================================================================================================
class FakeMjpeg(FakeHttpCamera):
    """Generic MJPEG camera: /mjpeg (also /video.mjpg, /mjpg/video.mjpg) as multipart/x-mixed-replace, and
    /snapshot.jpg. ``?frames=N`` ends the stream after N parts (handy in tests); ``?channel=N`` selects channel."""
    brand = "mjpeg"
    model = "MJPEG-CAM"
    default_auth = "none"
    BOUNDARY = "camkitboundary"
    STREAM_PATHS = ("/mjpeg", "/video.mjpg", "/mjpg/video.mjpg")

    def __init__(self, *a, fps=5, **kw):
        super().__init__(*a, **kw)
        self.fps = float(fps)

    def urls(self):
        b = self.base_url
        return {"stream": b + "/mjpeg", "snapshot": b + "/snapshot.jpg"}

    def route(self, h, method, path, q):
        ch = int(q.get("channel", "1") or 1)
        if path == "/snapshot.jpg":
            self._send(h, 200, self.jpeg(ch), "image/jpeg")
            return True
        if path not in self.STREAM_PATHS:
            return False
        limit = int(q.get("frames", "0") or 0)
        h.send_response(200)
        h.send_header("Content-Type", "multipart/x-mixed-replace; boundary=%s" % self.BOUNDARY)
        h.send_header("Cache-Control", "no-cache")
        h.send_header("Connection", "close")
        h.end_headers()
        h.close_connection = True
        with self._lock:
            self.requests.append((h.command, h.path, 200))
        sent, period = 0, 1.0 / max(0.1, self.fps)
        while not self._stop.is_set():
            jpg = self.jpeg(ch)
            h.wfile.write(("--%s\r\nContent-Type: image/jpeg\r\nContent-Length: %d\r\n\r\n"
                           % (self.BOUNDARY, len(jpg))).encode("ascii") + jpg + b"\r\n")
            h.wfile.flush()
            sent += 1
            if limit and sent >= limit:
                break
            self._stop.wait(period)
        return True
