"""100.43.0 — اكتشاف كاميرات الشبكة + ONVIF (بلا واجهة؛ الواجهة بـ gui/campage.py).

• اكتشاف: WS-Discovery (رسالة ONVIF على 239.255.255.250:3702 — كل كاميرا ONVIF بترد بعنوانها واسمها وموديلها)،
  وفحص منافذ خفيف لشبكة /24 تبع الجهاز (554 RTSP، 8000 Hikvision، 37777 Dahua، 34567 XMeye، 8554).
  الماركة بتنعرف من رد ONVIF أو من صفحة الكاميرا الرئيسية (بلا اسم مستخدم ولا كلمة سر — ما في خطر قفل) أو من المنفذ.
• ONVIF: بيسأل الكاميرا نفسها عن رابط البث (عالية وخفيفة) ورابط الصورة وموديلها، بمصادقة WS-Security
  (PasswordDigest)، ومرة وحدة بس: رفض = وقف فوراً (cameras.mark_bad_auth) حتى ما تنقفل الكاميرا.
• ما في شي بينحفظ هون: النتيجة بترجع للشاشة، ومدير النظام بيقرّر يربط."""
import base64
import hashlib
import ipaddress
import os
import re
import socket
import threading
import time
import uuid
import xml.etree.ElementTree as ET
from datetime import datetime, timezone
from urllib.parse import unquote, urlsplit

from . import cameras as C

WSD_ADDR = ("239.255.255.250", 3702)
SCAN_PORTS = (554, 8554, 8000, 37777, 34567)
CAM_PORTS = {554, 8554, 37777, 34567}                  # منفذ واحد منهم مفتوح = جهاز بث (8000 لحاله ممكن يكون أي برنامج)
PORT_BRAND = {8000: "hikvision", 37777: "dahua", 34567: "xmeye"}
# كلمات بتبيّن الماركة (من رد ONVIF أو صفحة الكاميرا) — الترتيب مهم: الأدق أول
BRAND_WORDS = (("ezviz", "ezviz"), ("hikvision", "hikvision"), ("hilook", "hikvision"), ("hiwatch", "hikvision"),
               ("app-webs", "hikvision"), ("dnvrs-webs", "hikvision"), ("dahua", "dahua"), ("imou", "dahua"),
               ("login to ", "dahua"), ("provision", "provision"), ("uniview", "uniview"), ("uniarch", "uniview"),
               ("axis", "axis"), ("hanwha", "hanwha"), ("wisenet", "hanwha"), ("samsung techwin", "hanwha"),
               ("reolink", "reolink"), ("tapo", "tplink"), ("vigi", "tplink"), ("tp-link", "tplink"), ("milesight", "milesight"),
               ("vivotek", "vivotek"), ("bosch", "bosch"), ("foscam", "foscam"), ("netsurveillance", "xmeye"), ("xmeye", "xmeye"))

NS_WSSE = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-secext-1.0.xsd"
NS_WSU = "http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-wssecurity-utility-1.0.xsd"
NS_DEV = "http://www.onvif.org/ver10/device/wsdl"
NS_MEDIA = "http://www.onvif.org/ver10/media/wsdl"
NS_TT = "http://www.onvif.org/ver10/schema"


class OnvifAuth(Exception):
    """الكاميرا رفضت اسم المستخدم/كلمة السر."""


class OnvifError(Exception):
    pass


# ------------------------------------------------------------------ مساعدات
def guess_brand(text):
    t = str(text or "").lower()
    for w, b in BRAND_WORDS:
        if w in t:
            return b
    return ""


def _local(tag):
    return tag.rsplit("}", 1)[-1]


def _find(root, name):
    for el in root.iter():
        if _local(el.tag) == name:
            return el
    return None


def _findall(root, name):
    return [el for el in root.iter() if _local(el.tag) == name]


def _text(root, name):
    el = _find(root, name)
    return (el.text or "").strip() if el is not None and el.text else ""


def local_ipv4():
    """عناوين IPv4 تبع هالجهاز على الشبكة المحلية (بلا 127 و169.254)."""
    ips = set()
    try:
        for ai in socket.getaddrinfo(socket.gethostname(), None, socket.AF_INET):
            ips.add(ai[4][0])
    except OSError:
        pass
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        try:
            s.connect(("10.255.255.255", 1)); ips.add(s.getsockname()[0])           # ما بيبعت شي — بس بيختار الواجهة
        finally:
            s.close()
    except OSError:
        pass
    out = []
    for ip in ips:
        try:
            a = ipaddress.ip_address(ip)
        except ValueError:
            continue
        if a.is_private and not a.is_loopback and not a.is_link_local:
            out.append(ip)
    return sorted(out)


def subnet_hosts(ip):
    """كل عناوين /24 تبع هالعنوان إلا هو نفسه."""
    net = ipaddress.ip_network(ip + "/24", strict=False)
    return [str(h) for h in net.hosts() if str(h) != ip]


# ------------------------------------------------------------------ WS-Discovery
PROBE = ('<?xml version="1.0" encoding="UTF-8"?>'
         '<e:Envelope xmlns:e="http://www.w3.org/2003/05/soap-envelope" xmlns:w="http://schemas.xmlsoap.org/ws/2004/08/addressing" '
         'xmlns:d="http://schemas.xmlsoap.org/ws/2005/04/discovery" xmlns:dn="http://www.onvif.org/ver10/network/wsdl">'
         '<e:Header><w:MessageID>uuid:%s</w:MessageID><w:To e:mustUnderstand="true">urn:schemas-xmlsoap-org:ws:2005:04:discovery</w:To>'
         '<w:Action e:mustUnderstand="true">http://schemas.xmlsoap.org/ws/2005/04/discovery/Probe</w:Action></e:Header>'
         '<e:Body><d:Probe><d:Types>dn:NetworkVideoTransmitter</d:Types></d:Probe></e:Body></e:Envelope>')


def parse_probe_match(data, sender_ip=""):
    """رد WS-Discovery → {"ip", "xaddr", "name", "hardware", "brand"} أو None."""
    try:
        root = ET.fromstring(data)
    except ET.ParseError:
        return None
    xaddrs = _text(root, "XAddrs").split()
    scopes = [unquote(x) for x in _text(root, "Scopes").split()]
    if not xaddrs:
        return None
    xaddr = next((x for x in xaddrs if sender_ip and sender_ip in x), xaddrs[0])
    ip = sender_ip or (urlsplit(xaddr).hostname or "")

    def scope(kind):
        pre = "onvif://www.onvif.org/%s/" % kind
        return next((s[len(pre):].replace("_", " ") for s in scopes if s.lower().startswith(pre.lower())), "")
    name, hw = scope("name"), scope("hardware")
    return {"ip": ip, "xaddr": xaddr, "name": name, "hardware": hw, "brand": guess_brand(" ".join(scopes))}


def ws_discover(timeout=2.5, ifaces=None, target=WSD_ADDR):
    """{العنوان: رد ONVIF} — رسالة Probe على كل واجهة شبكة (target للاختبارات: عنوان unicast بدل multicast)."""
    found = {}
    socks = []
    for ip in (ifaces if ifaces is not None else (local_ipv4() or ["0.0.0.0"])):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)
            if ipaddress.ip_address(target[0]).is_multicast:
                s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_TTL, 2)
                if ip != "0.0.0.0":
                    s.setsockopt(socket.IPPROTO_IP, socket.IP_MULTICAST_IF, socket.inet_aton(ip))
            if ip != "0.0.0.0":
                s.bind((ip, 0))
            s.settimeout(0.2)
            msg = (PROBE % uuid.uuid4()).encode("utf-8")
            s.sendto(msg, target); s.sendto(msg, target)                  # UDP ممكن يضيع — مرتين
            socks.append(s)
        except OSError:
            continue
    end = time.monotonic() + timeout
    try:
        while socks and time.monotonic() < end:
            for s in socks:
                try:
                    data, addr = s.recvfrom(65535)
                except (socket.timeout, OSError):
                    continue
                m = parse_probe_match(data, addr[0])
                if m and m["ip"] not in found:
                    found[m["ip"]] = m
    finally:
        for s in socks:
            s.close()
    return found


# ------------------------------------------------------------------ فحص المنافذ + بصمة الماركة
def scan(hosts, ports=SCAN_PORTS, timeout=0.35, workers=128):
    """{العنوان: [المنافذ المفتوحة]} بالتوازي."""
    jobs = [(h, p) for h in hosts for p in ports]
    out = {}
    lock = threading.Lock()
    it = iter(jobs)

    def run():
        while True:
            with lock:
                job = next(it, None)
            if job is None:
                return
            if C.port_open(job[0], job[1], timeout):
                with lock:
                    out.setdefault(job[0], []).append(job[1])
    ths = [threading.Thread(target=run, daemon=True) for _ in range(min(workers, max(1, len(jobs))))]
    for t in ths:
        t.start()
    for t in ths:
        t.join()
    return {h: sorted(p) for h, p in out.items()}


def fingerprint(ip, port=80, timeout=1.5):
    """الماركة من صفحة الكاميرا الرئيسية بلا تسجيل دخول (رأس Server وWWW-Authenticate وأول 64KB)."""
    url = "http://%s%s/" % (C.host(ip), "" if port == 80 else ":%d" % port)
    try:
        import requests
        s = requests.Session(); s.trust_env = False
        try:
            r = s.get(url, timeout=(timeout, timeout), stream=True, allow_redirects=True)
            body = b""
            for chunk in r.iter_content(16384):
                body += chunk
                if len(body) >= 65536:
                    break
            r.close()
            text = " ".join((r.headers.get("Server", ""), r.headers.get("WWW-Authenticate", ""), body.decode("utf-8", "replace")))
        finally:
            s.close()
    except Exception:
        return ""
    return guess_brand(text)


def discover(timeout=2.5, scan_lan=True, ifaces=None, hosts=None, ports=SCAN_PORTS, wsd_target=WSD_ADDR):
    """كل الكاميرات اللي لقيناها: [{"ip", "brand", "label", "model", "rtsp_port", "http_port", "onvif", "ports", "source"}].
    hosts: قائمة عناوين بدل شبكة /24 (للاختبارات)."""
    res = {}
    th = None
    wsd = {}

    def run_wsd():
        wsd.update(ws_discover(timeout, ifaces, wsd_target))
    th = threading.Thread(target=run_wsd, daemon=True); th.start()
    opened = {}
    if hosts is not None:
        opened = scan(hosts, ports)
    elif scan_lan:
        lan = []
        for ip in (ifaces if ifaces is not None else local_ipv4())[:3]:
            lan += subnet_hosts(ip)
        opened = scan(sorted(set(lan)), ports)
    th.join(timeout + 1.0)
    for ip in set(wsd) | set(opened):
        w = wsd.get(ip) or {}
        ps = opened.get(ip, [])
        if not w and not (set(ps) & CAM_PORTS):
            continue
        xport = urlsplit(w["xaddr"]).port if w.get("xaddr") else None
        http_port = xport or 80
        b = w.get("brand") or fingerprint(ip, 80) or (fingerprint(ip, xport) if xport and xport != 80 else "")
        if not b:
            b = next((PORT_BRAND[p] for p in ps if p in PORT_BRAND), "")
        if not b:
            b = "onvif" if w else "generic"
        if b != "onvif" and not w:
            http_port = C.BRANDS[b]["http_port"] if b in C.BRANDS else 80
        rtsp = next((p for p in ps if p in CAM_PORTS and p not in PORT_BRAND), C.BRANDS.get(b, C.BRANDS["generic"])["rtsp_port"])
        model = w.get("hardware") or ""
        name = w.get("name") or ""
        res[ip] = {"ip": ip, "brand": b, "label": C.BRAND_LABELS.get(b, b), "model": model, "name": name, "rtsp_port": rtsp,
                   "http_port": http_port, "onvif": w.get("xaddr", ""), "ports": ps, "source": "onvif" if w else "scan"}
    return sorted(res.values(), key=lambda d: tuple(int(x) if x.isdigit() else 0 for x in d["ip"].split(".")))


# ------------------------------------------------------------------ ONVIF (SOAP + WS-Security)
def _security(user, password, offset=0.0):
    nonce = os.urandom(16)
    created = datetime.fromtimestamp(time.time() + offset, timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.000Z")
    digest = base64.b64encode(hashlib.sha1(nonce + created.encode() + str(password or "").encode("utf-8")).digest()).decode()
    from xml.sax.saxutils import escape
    return ('<Security s:mustUnderstand="1" xmlns="%s"><UsernameToken><Username>%s</Username>'
            '<Password Type="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-username-token-profile-1.0#PasswordDigest">%s</Password>'
            '<Nonce EncodingType="http://docs.oasis-open.org/wss/2004/01/oasis-200401-wss-soap-message-security-1.0#Base64Binary">%s</Nonce>'
            '<Created xmlns="%s">%s</Created></UsernameToken></Security>'
            % (NS_WSSE, escape(str(user or "")), digest, base64.b64encode(nonce).decode(), NS_WSU, created))


class Onvif:
    """عميل ONVIF صغير: الوقت، معلومات الجهاز، Media XAddr، البروفايلات، رابط البث ورابط الصورة."""

    def __init__(self, xaddr, user="", password="", timeout=4.0):
        self.xaddr, self.user, self.password, self.timeout = xaddr, user or "", password or "", timeout
        self.offset = 0.0; self.media = ""; self._http_digest = False

    def call(self, url, body, auth=True):
        import requests
        from requests.auth import HTTPDigestAuth
        env = ('<?xml version="1.0" encoding="UTF-8"?><s:Envelope xmlns:s="http://www.w3.org/2003/05/soap-envelope">'
               '<s:Header>%s</s:Header><s:Body>%s</s:Body></s:Envelope>'
               % (_security(self.user, self.password, self.offset) if (auth and self.user) else "", body))
        s = requests.Session(); s.trust_env = False
        try:
            hd = {"Content-Type": "application/soap+xml; charset=utf-8"}
            da = HTTPDigestAuth(self.user, self.password) if (auth and self._http_digest) else None
            r = s.post(url, data=env.encode("utf-8"), headers=hd, timeout=(min(2.5, self.timeout), self.timeout), auth=da)
            if (r.status_code == 401 and auth and self.user and not self._http_digest
                    and "digest" in str(r.headers.get("WWW-Authenticate", "")).lower() and b"NotAuthorized" not in r.content):
                self._http_digest = True                         # بعض الكاميرات بدها HTTP Digest فوق WS-Security
                r = s.post(url, data=env.encode("utf-8"), headers=hd, timeout=(min(2.5, self.timeout), self.timeout),
                           auth=HTTPDigestAuth(self.user, self.password))
            data = r.content[:2 * 1024 * 1024]
        except Exception as e:
            raise OnvifError(C.redact(str(e))[:160])
        finally:
            s.close()
        low = data.lower()
        if r.status_code == 401 or b"notauthorized" in low or b"failedauthentication" in low:
            raise OnvifAuth(C.AUTH_ERR)
        try:
            root = ET.fromstring(data)
        except ET.ParseError:
            raise OnvifError("رد ONVIF غير مفهوم (HTTP %s)" % r.status_code)
        if _find(root, "Fault") is not None:
            raise OnvifError("ONVIF: " + (_text(root, "Text") or _text(root, "Value") or "Fault")[:120])
        return root

    def sync_time(self):
        """فرق ساعة الكاميرا (WS-Security بيرفض إذا الوقت مختلف كثير). بلا مصادقة."""
        try:
            root = self.call(self.xaddr, '<GetSystemDateAndTime xmlns="%s"/>' % NS_DEV, auth=False)
            u = _find(root, "UTCDateTime")
            if u is None:
                return
            g = lambda n: int(_text(u, n) or 0)
            cam = datetime(g("Year"), g("Month"), g("Day"), g("Hour"), g("Minute"), g("Second"), tzinfo=timezone.utc).timestamp()
            self.offset = cam - time.time()
        except Exception:
            self.offset = 0.0

    def device_info(self):
        root = self.call(self.xaddr, '<GetDeviceInformation xmlns="%s"/>' % NS_DEV)
        return {k: _text(root, k) for k in ("Manufacturer", "Model", "FirmwareVersion", "SerialNumber")}

    def media_xaddr(self):
        root = self.call(self.xaddr, '<GetCapabilities xmlns="%s"><Category>Media</Category></GetCapabilities>' % NS_DEV)
        m = _find(root, "Media")
        x = _text(m, "XAddr") if m is not None else ""
        self.media = _same_host(x, self.xaddr) if x else self.xaddr
        return self.media

    def profiles(self):
        root = self.call(self.media or self.media_xaddr(), '<GetProfiles xmlns="%s"/>' % NS_MEDIA)
        out = []
        for p in _findall(root, "Profiles"):
            tok = p.get("token") or ""
            w = h = 0
            r = _find(p, "Resolution")
            if r is not None:
                w, h = int(_text(r, "Width") or 0), int(_text(r, "Height") or 0)
            if tok:
                out.append({"token": tok, "w": w, "h": h, "name": _text(p, "Name")})
        return out

    def stream_uri(self, token):
        body = ('<GetStreamUri xmlns="%s"><StreamSetup><Stream xmlns="%s">RTP-Unicast</Stream><Transport xmlns="%s"><Protocol>RTSP</Protocol>'
                '</Transport></StreamSetup><ProfileToken>%s</ProfileToken></GetStreamUri>' % (NS_MEDIA, NS_TT, NS_TT, token))
        return _text(self.call(self.media or self.media_xaddr(), body), "Uri")

    def snapshot_uri(self, token):
        try:
            return _text(self.call(self.media or self.media_xaddr(), '<GetSnapshotUri xmlns="%s"><ProfileToken>%s</ProfileToken></GetSnapshotUri>'
                                   % (NS_MEDIA, token)), "Uri")
        except OnvifAuth:
            raise
        except Exception:
            return ""


def _same_host(url, ref):
    """الكاميرا أحياناً بترد بعنوان داخلي تاني — منحط عنوانها الحقيقي (من ref) مع منفذ ومسار الرابط."""
    u, r = urlsplit(url), urlsplit(ref)
    if not u.hostname or not r.hostname:
        return url
    port = (":%d" % u.port) if u.port else ""
    return "%s://%s%s%s%s" % (u.scheme or "http", C.host(r.hostname), port, u.path, ("?" + u.query) if u.query else "")


def xaddr_for(cam):
    port = int(cam.get("http_port") or 80)
    return "http://%s%s/onvif/device_service" % (C.host(cam.get("ip")), "" if port == 80 else ":%d" % port)


def to_template(main, sub=""):
    """رابطين ONVIF → (قالب واحد بـ {ip} {port} و{s:عالية|خفيفة}، منفذ RTSP)."""
    um = urlsplit(main)
    port = um.port or 554

    def tail(u):
        u = urlsplit(u)
        return u.path + (("?" + u.query) if u.query else "")
    a, b = tail(main), tail(sub) if sub else ""
    if b and b != a and not re.search(r"[{}|]", a + b):
        i = 0
        while i < min(len(a), len(b)) and a[i] == b[i]:
            i += 1
        j = 0
        while j < min(len(a), len(b)) - i and a[len(a) - 1 - j] == b[len(b) - 1 - j]:
            j += 1
        mid = "{s:%s|%s}" % (a[i:len(a) - j], b[i:len(b) - j])
        path = a[:i] + mid + a[len(a) - j:]
    else:
        path = a
    return "%s://{ip}:{port}%s" % (um.scheme or "rtsp", path), port


def snap_template(uri, onvif_port=80):
    """رابط الصورة من ONVIF → مسار نسبي (نفس منفذ ONVIF/HTTP) أو رابط كامل بـ {ip} (منفذ أو بروتوكول تاني)."""
    u = urlsplit(uri)
    if not u.scheme or not u.path:
        return ""
    tail = u.path + (("?" + u.query) if u.query else "")
    port = u.port or (443 if u.scheme == "https" else 80)
    if u.scheme == "http" and port == int(onvif_port or 80):
        return tail
    return "%s://{ip}%s%s" % (u.scheme, "" if port in (80, 443) else ":%d" % port, tail)


def onvif_setup(cam, password, timeout=4.0):
    """يسأل الكاميرا عن كل شي: {"rtsp_tpl", "rtsp_port", "snap_path", "http_port", "model", "manufacturer", "profiles"}.
    رفض = OnvifAuth (وبتنحفظ ببصمة الرفض حتى ما نعيد)."""
    if C.auth_blocked(cam, password):
        raise OnvifAuth(C.AUTH_ERR)
    o = Onvif(xaddr_for(cam), cam.get("username"), password, timeout)
    o.sync_time()
    try:
        info = o.device_info()
        profs = o.profiles()
        if not profs:
            raise OnvifError("لم تُرجع الكاميرا أي ملف تعريف بث (ONVIF)")
        main = o.stream_uri(profs[0]["token"])
        sub = o.stream_uri(profs[1]["token"]) if len(profs) > 1 else ""
        snap = o.snapshot_uri(profs[0]["token"])
    except OnvifAuth:
        C.mark_bad_auth(cam, password)
        raise
    if not main:
        raise OnvifError("لم تُرجع الكاميرا رابط بث (ONVIF)")
    tpl, rport = to_template(main, sub)
    out = {"rtsp_tpl": tpl, "rtsp_port": rport, "snap_path": "", "http_port": int(cam.get("http_port") or 80),
           "model": (info.get("Model") or "")[:120], "manufacturer": info.get("Manufacturer") or "", "profiles": profs}
    if snap:
        out["snap_path"] = snap_template(snap, out["http_port"])
    return out
