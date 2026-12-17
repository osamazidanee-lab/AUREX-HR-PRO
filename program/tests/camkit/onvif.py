"""FakeOnvif: a small ONVIF camera for tests (device + media services, WS-Security PasswordDigest, WS-Discovery).

* POST /onvif/device_service and /onvif/media_service (SOAP 1.2):
  GetSystemDateAndTime (no auth), GetDeviceInformation, GetCapabilities, GetProfiles, GetStreamUri, GetSnapshotUri.
* Auth: WS-Security UsernameToken with PasswordDigest = base64(sha1(nonce + created + password)). A bad digest answers
  HTTP 400 with a ter:NotAuthorized fault and counts in ``failed_logins``.
* ``stream_uris``: profile token -> RTSP URI (defaults look like Hikvision: .../Streaming/Channels/101 and 102).
* ``snapshot_uri``: what GetSnapshotUri returns ("" = the call faults, like cameras without snapshots).
* WS-Discovery: ``udp_port`` answers a Probe sent to 127.0.0.1:<udp_port> with a ProbeMatch (XAddrs + scopes).
Does not import or change app code.
"""
import base64
import hashlib
import re
import socket
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

FAULT = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" xmlns:ter="http://www.onvif.org/ver10/error">'
         '<s:Body><s:Fault><s:Code><s:Value>s:Sender</s:Value><s:Subcode><s:Value>ter:NotAuthorized</s:Value></s:Subcode></s:Code>'
         '<s:Reason><s:Text xml:lang="en">Sender not Authorized</s:Text></s:Reason></s:Fault></s:Body></s:Envelope>')


def _env(body):
    return ('<?xml version="1.0" encoding="UTF-8"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope" '
            'xmlns:tds="http://www.onvif.org/ver10/device/wsdl" xmlns:trt="http://www.onvif.org/ver10/media/wsdl" '
            'xmlns:tt="http://www.onvif.org/ver10/schema"><s:Body>%s</s:Body></s:Envelope>' % body)


class FakeOnvif:
    def __init__(self, user="admin", password="Admin12345", manufacturer="HIKVISION", model="DS-2CD2143G2-I",
                 stream_uris=None, snapshot_uri=None, host="127.0.0.1"):
        self.user, self.password, self.manufacturer, self.model = user, password, manufacturer, model
        self.host = host
        self.stream_uris = stream_uris
        self.snapshot_uri = snapshot_uri
        self.failed_logins = 0
        self.calls = []
        self.httpd = None
        self.udp = None
        self.udp_port = 0

    # ---------------------------------------------------------------- lifecycle
    def start(self):
        cam = self

        class H(BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                self.send_response(401); self.send_header("WWW-Authenticate", 'Digest realm="IP Camera(C1234)"')
                self.send_header("Server", "App-webs/"); self.send_header("Content-Length", "0"); self.end_headers()

            def do_POST(self):
                n = int(self.headers.get("Content-Length") or 0)
                code, body = cam.handle(self.rfile.read(n).decode("utf-8", "replace"))
                data = body.encode("utf-8")
                self.send_response(code); self.send_header("Content-Type", "application/soap+xml; charset=utf-8")
                self.send_header("Content-Length", str(len(data))); self.end_headers(); self.wfile.write(data)
        self.httpd = ThreadingHTTPServer((self.host, 0), H)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); self.udp.bind((self.host, 0)); self.udp.settimeout(0.2)
        self.udp_port = self.udp.getsockname()[1]; self._stop = threading.Event()
        threading.Thread(target=self._wsd, daemon=True).start()
        if self.stream_uris is None:
            self.stream_uris = {"Profile_1": "rtsp://%s:554/Streaming/Channels/101?transportmode=unicast" % self.host,
                                "Profile_2": "rtsp://%s:554/Streaming/Channels/102?transportmode=unicast" % self.host}
        if self.snapshot_uri is None:
            self.snapshot_uri = "http://%s/onvif-http/snapshot?Profile_1" % self.host
        return self

    def stop(self):
        if self.httpd:
            self.httpd.shutdown(); self.httpd.server_close()
        if self.udp:
            self._stop.set(); self.udp.close()

    def __enter__(self):
        return self.start()

    def __exit__(self, *a):
        self.stop()

    @property
    def port(self):
        return self.httpd.server_address[1]

    @property
    def xaddr(self):
        return "http://%s:%d/onvif/device_service" % (self.host, self.port)

    # ---------------------------------------------------------------- SOAP
    def _auth_ok(self, xml):
        u = re.search(r"<(?:\w+:)?Username>([^<]*)<", xml)
        p = re.search(r"<(?:\w+:)?Password[^>]*>([^<]*)<", xml)
        nn = re.search(r"<(?:\w+:)?Nonce[^>]*>([^<]*)<", xml)
        cr = re.search(r"<(?:\w+:)?Created[^>]*>([^<]*)<", xml)
        if not (u and p and nn and cr) or u.group(1) != self.user:
            return False
        want = base64.b64encode(hashlib.sha1(base64.b64decode(nn.group(1)) + cr.group(1).encode() + self.password.encode()).digest()).decode()
        return want == p.group(1)

    def handle(self, xml):
        op = re.search(r"<s:Body>\s*<(?:\w+:)?(\w+)", xml) or re.search(r"Body>\s*<(?:\w+:)?(\w+)", xml)
        op = op.group(1) if op else ""
        self.calls.append(op)
        if op == "GetSystemDateAndTime":
            n = datetime.now(timezone.utc)
            return 200, _env("<tds:GetSystemDateAndTimeResponse><tds:SystemDateAndTime><tt:UTCDateTime><tt:Time><tt:Hour>%d</tt:Hour>"
                             "<tt:Minute>%d</tt:Minute><tt:Second>%d</tt:Second></tt:Time><tt:Date><tt:Year>%d</tt:Year><tt:Month>%d</tt:Month>"
                             "<tt:Day>%d</tt:Day></tt:Date></tt:UTCDateTime></tds:SystemDateAndTime></tds:GetSystemDateAndTimeResponse>"
                             % (n.hour, n.minute, n.second, n.year, n.month, n.day))
        if not self._auth_ok(xml):
            self.failed_logins += 1
            return 400, FAULT
        if op == "GetDeviceInformation":
            return 200, _env("<tds:GetDeviceInformationResponse><tds:Manufacturer>%s</tds:Manufacturer><tds:Model>%s</tds:Model>"
                             "<tds:FirmwareVersion>V5.7.3</tds:FirmwareVersion><tds:SerialNumber>FAKE123</tds:SerialNumber>"
                             "<tds:HardwareId>88</tds:HardwareId></tds:GetDeviceInformationResponse>" % (self.manufacturer, self.model))
        if op == "GetCapabilities":
            return 200, _env("<tds:GetCapabilitiesResponse><tds:Capabilities><tt:Media><tt:XAddr>http://10.9.9.9:%d/onvif/media_service</tt:XAddr>"
                             "</tt:Media></tds:Capabilities></tds:GetCapabilitiesResponse>" % self.port)
        if op == "GetProfiles":
            ps = "".join('<trt:Profiles token="%s" fixed="true"><tt:Name>%s</tt:Name><tt:VideoEncoderConfiguration><tt:Resolution>'
                         '<tt:Width>%d</tt:Width><tt:Height>%d</tt:Height></tt:Resolution></tt:VideoEncoderConfiguration></trt:Profiles>'
                         % (t, t, 1920 if i == 0 else 640, 1080 if i == 0 else 360) for i, t in enumerate(self.stream_uris))
            return 200, _env("<trt:GetProfilesResponse>%s</trt:GetProfilesResponse>" % ps)
        tok = re.search(r"ProfileToken>([^<]+)<", xml)
        tok = tok.group(1) if tok else ""
        if op == "GetStreamUri":
            return 200, _env("<trt:GetStreamUriResponse><trt:MediaUri><tt:Uri>%s</tt:Uri></trt:MediaUri></trt:GetStreamUriResponse>"
                             % self.stream_uris.get(tok, "").replace("&", "&amp;"))
        if op == "GetSnapshotUri":
            if not self.snapshot_uri:
                return 500, FAULT.replace("NotAuthorized", "ActionNotSupported").replace("Sender not Authorized", "No snapshot")
            return 200, _env("<trt:GetSnapshotUriResponse><trt:MediaUri><tt:Uri>%s</tt:Uri></trt:MediaUri></trt:GetSnapshotUriResponse>"
                             % self.snapshot_uri.replace("&", "&amp;"))
        return 500, FAULT.replace("NotAuthorized", "ActionNotSupported")

    # ---------------------------------------------------------------- WS-Discovery (unicast on loopback)
    def _wsd(self):
        while not self._stop.is_set():
            try:
                data, addr = self.udp.recvfrom(65535)
            except (socket.timeout, OSError):
                continue
            if b"Probe" not in data:
                continue
            rid = re.search(rb"MessageID>([^<]+)<", data)
            scopes = ("onvif://www.onvif.org/type/video_encoder onvif://www.onvif.org/name/%s onvif://www.onvif.org/hardware/%s "
                      "onvif://www.onvif.org/location/city/hangzhou" % (self.manufacturer, self.model))
            msg = ('<?xml version="1.0" encoding="UTF-8"?><e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope" '
                   'xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing" xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery">'
                   '<e:Header><w:RelatesTo>%s</w:RelatesTo></e:Header><e:Body><d:ProbeMatches><d:ProbeMatch>'
                   '<w:EndpointReference><w:Address>urn:uuid:fake</w:Address></w:EndpointReference><d:Types>dn:NetworkVideoTransmitter</d:Types>'
                   '<d:Scopes>%s</d:Scopes><d:XAddrs>%s</d:XAddrs><d:MetadataVersion>1</d:MetadataVersion></d:ProbeMatch></d:ProbeMatches>'
                   '</e:Body></e:Envelope>' % ((rid.group(1).decode() if rid else ""), scopes, self.xaddr))
            try:
                self.udp.sendto(msg.encode("utf-8"), addr)
            except OSError:
                pass
