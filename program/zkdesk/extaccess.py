# -*- coding: utf-8 -*-
"""100.21.0 — تطبيق الجوال من خارج الشركة (الإنترنت) بضغطة تفعيل.

طرق فتح الاتصال:
  ① تلقائي UPnP: البرنامج يطلب من الراوتر يفتح البورت الخارجي ويوجّهه لخادم الجوال على السيرفر، ويجدّده كل ساعة.
  ② يدوي: البرنامج يعطي القيم بالضبط (البورت الخارجي/الداخلي وعنوان السيرفر) ويفحص بعدها.
  ③ نفق آمن (Tailscale/VPN): لا بورت مفتوح بالراوتر — البرنامج يكتشف عنوان النفق ويضيفه للجوالات.
الحماية: بورت تطبيق الجوال فقط هو المفتوح (SQL وغيره مقفول للإنترنت)، الاتصال مشفّر TLS بشهادة مثبّتة بالتطبيق،
كل طلب موقّع HMAC، حظر تلقائي بعد محاولات خاطئة، الجوالات المرتبطة فقط، إشعار عند دخول من عنوان جديد، وخيار
«وقت الدوام فقط». واسم ثابت (DuckDNS) لو تغيّر عنوان الإنترنت."""
import ipaddress
import json
import re
import socket
import subprocess
import sys
import time
import urllib.parse
import urllib.request
from xml.etree import ElementTree as ET

from . import netsys

SSDP = ("239.255.255.250", 1900)
ST_LIST = ("urn:schemas-upnp-org:service:WANIPConnection:1", "urn:schemas-upnp-org:service:WANIPConnection:2",
           "urn:schemas-upnp-org:service:WANPPPConnection:1", "urn:schemas-upnp-org:device:InternetGatewayDevice:1")
DESC = "AUREX HR PRO Mobile"
LEASE = 7200


def classify_ip(ip):
    """public / cgnat / private / none"""
    try:
        a = ipaddress.ip_address(str(ip).strip())
    except ValueError:
        return "none"
    if a in ipaddress.ip_network("100.64.0.0/10"):
        return "cgnat"
    if a.is_private or a.is_loopback or a.is_link_local:
        return "private"
    return "public"


def public_ip(opener=None, timeout=6):
    """عنوان الإنترنت الحقيقي (خدمتان احتياطيتان)."""
    op = opener or (lambda u: urllib.request.urlopen(u, timeout=timeout).read().decode().strip())
    for u in ("https://api.ipify.org", "https://ifconfig.me/ip"):
        try:
            ip = op(u)
            if classify_ip(ip) == "public":
                return ip
        except Exception:
            continue
    return ""


# ------------------------------------------------------------------ UPnP IGD
def discover(timeout=2.5, sock_factory=None):
    """يجد الراوتر (IGD) ← رابط وصف الجهاز أو ''."""
    s = (sock_factory or (lambda: socket.socket(socket.AF_INET, socket.SOCK_DGRAM, socket.IPPROTO_UDP)))()
    try:
        s.settimeout(0.6)
        for st in ST_LIST:
            msg = "M-SEARCH * HTTP/1.1\r\nHOST: 239.255.255.250:1900\r\nMAN: \"ssdp:discover\"\r\nMX: 2\r\nST: %s\r\n\r\n" % st
            try:
                s.sendto(msg.encode(), SSDP)
            except OSError:
                pass
        end = time.time() + timeout
        while time.time() < end:
            try:
                data, _ = s.recvfrom(4096)
            except (socket.timeout, OSError):
                continue
            m = re.search(rb"(?im)^location:\s*(\S+)", data)
            if m:
                return m.group(1).decode()
    finally:
        s.close()
    return ""


def lan_http_url(u):
    """100.29.2 (أمان): رابط الراوتر (UPnP) يجب أن يكون http(s) على عنوان داخلي — لا file:// ولا عنواناً على الإنترنت.
    الرابط يصل من أي جهاز على الشبكة يرد على نداء SSDP، ويُحفظ بالقاعدة المشتركة ويُستعمل كل ساعة."""
    try:
        p = urllib.parse.urlsplit(str(u or ""))
        host = p.hostname or ""
        return p.scheme in ("http", "https") and bool(host) and classify_ip(host) == "private"
    except ValueError:
        return False


def control_url(desc_url, fetch=None):
    """← (controlURL, serviceType) لخدمة WANIPConnection/WANPPPConnection."""
    if fetch is None and not lan_http_url(desc_url):
        return "", ""
    xml = (fetch or (lambda u: urllib.request.urlopen(u, timeout=5).read()))(desc_url)
    root = ET.fromstring(xml)
    ns = {"d": "urn:schemas-upnp-org:device-1-0"}
    base = root.findtext("d:URLBase", default="", namespaces=ns) or desc_url
    for svc in root.iter("{urn:schemas-upnp-org:device-1-0}service"):
        st = svc.findtext("d:serviceType", default="", namespaces=ns)
        if "WANIPConnection" in st or "WANPPPConnection" in st:
            cu = urllib.parse.urljoin(base, svc.findtext("d:controlURL", default="", namespaces=ns))
            if fetch is None and not lan_http_url(cu):
                return "", ""
            return cu, st
    return "", ""


def _soap(url, st, action, args, post=None):
    body = ('<?xml version="1.0"?><s:Envelope xmlns:s="http://schemas.xmlsoap.org/soap/envelope/" s:encodingStyle="http://schemas.xmlsoap.org/soap/encoding/">'
            '<s:Body><u:%s xmlns:u="%s">%s</u:%s></s:Body></s:Envelope>') % (action, st, "".join("<%s>%s</%s>" % (k, v, k) for k, v in args), action)
    if post:
        return post(url, action, body)
    req = urllib.request.Request(url, body.encode(), {"Content-Type": 'text/xml; charset="utf-8"', "SOAPAction": '"%s#%s"' % (st, action)})
    return urllib.request.urlopen(req, timeout=6).read().decode("utf-8", "ignore")


def router_external_ip(url, st, post=None):
    out = _soap(url, st, "GetExternalIPAddress", [], post)
    m = re.search(r"<NewExternalIPAddress>([^<]*)<", out)
    return m.group(1).strip() if m else ""


def add_mapping(url, st, ext_port, lan_ip, int_port, post=None):
    _soap(url, st, "AddPortMapping", [("NewRemoteHost", ""), ("NewExternalPort", int(ext_port)), ("NewProtocol", "TCP"), ("NewInternalPort", int(int_port)),
                                     ("NewInternalClient", lan_ip), ("NewEnabled", 1), ("NewPortMappingDescription", DESC), ("NewLeaseDuration", LEASE)], post)
    return True


def delete_mapping(url, st, ext_port, post=None):
    _soap(url, st, "DeletePortMapping", [("NewRemoteHost", ""), ("NewExternalPort", int(ext_port)), ("NewProtocol", "TCP")], post)
    return True


# ------------------------------------------------------------------ DuckDNS
def duckdns_update(domain, token, ip="", opener=None):
    d = domain.strip().lower().replace(".duckdns.org", "")
    if not re.fullmatch(r"[a-z0-9-]{1,63}", d) or not re.fullmatch(r"[0-9a-f-]{36}", token.strip().lower()):
        raise ValueError("اسم DuckDNS أو الرمز غير صحيح")
    u = "https://www.duckdns.org/update?domains=%s&token=%s&ip=%s" % (d, token.strip(), urllib.parse.quote(ip))
    out = (opener or (lambda x: urllib.request.urlopen(x, timeout=8).read().decode()))(u)
    return out.strip().upper().startswith("OK")


# ------------------------------------------------------------------ Tailscale
def tailscale_ip(runner=None):
    try:
        out = (runner or (lambda: subprocess.run(["tailscale", "ip", "-4"], capture_output=True, text=True, timeout=5,
                                                 creationflags=0x08000000 if sys.platform == "win32" else 0).stdout))()
        ip = (out or "").strip().splitlines()[0].strip()
        return ip if classify_ip(ip) == "cgnat" else ""
    except Exception:
        return ""


# ------------------------------------------------------------------ التفعيل
def check_port(p):
    p = int(p)
    if not 1024 <= p <= 65535:
        raise ValueError("البورت الخارجي بين 1024 و 65535")
    return p


def enable(repo, mode="upnp", ext_port=48787, ddns="", token="", lan_ip=None, ops=None):
    """يفعّل الوصول من الإنترنت ← تقرير {ok, mode, public, router_ip, cgnat, address, steps:[...]}."""
    ops = ops or {}
    ext_port = check_port(ext_port)
    int_port = int(repo.num_setting("mobile_port", 8787))
    lan_ip = lan_ip or (netsys.lan_ips() or [""])[0]
    rep = {"ok": False, "mode": mode, "public": "", "router_ip": "", "cgnat": False, "address": "", "steps": []}
    pub = (ops.get("public_ip") or public_ip)()
    rep["public"] = pub
    if mode == "upnp":
        desc = (ops.get("discover") or discover)()
        if not desc:
            rep["steps"].append("الراوتر لا يدعم UPnP أو أنه مطفأ — فعّله من إعدادات الراوتر أو اختر «يدوي»")
            return rep
        url, st = (ops.get("control_url") or control_url)(desc)
        if not url:
            rep["steps"].append("الراوتر لا يعرض خدمة فتح البورتات"); return rep
        rip = (ops.get("router_ip") or (lambda: router_external_ip(url, st)))()
        rep["router_ip"] = rip
        if classify_ip(rip) in ("cgnat", "private") or (pub and rip and rip != pub):
            rep["cgnat"] = True
            rep["steps"].append("شركة الإنترنت تعطيك عنواناً مشتركاً (CGNAT) — فتح البورت لا يفيد. استخدم «نفق آمن» (Tailscale)")
            return rep
        (ops.get("add") or (lambda: add_mapping(url, st, ext_port, lan_ip, int_port)))()
        rep["steps"].append("تم فتح البورت %d على الراوتر ← %s:%d" % (ext_port, lan_ip, int_port))
        repo.set_setting("ext_upnp", json.dumps({"url": url, "st": st, "port": ext_port, "lan": lan_ip}))
    elif mode == "tunnel":
        tip = (ops.get("tailscale") or tailscale_ip)()
        if not tip:
            rep["steps"].append("Tailscale غير مثبّت أو غير متصل على السيرفر — ثبّته وسجّل دخولك ثم أعد المحاولة"); return rep
        rep["address"] = tip; ext_port = int_port
        rep["steps"].append("نفق آمن: عنوان السيرفر داخل النفق %s — لا بورت مفتوح بالراوتر" % tip)
    else:
        rep["steps"].append("افتح من الراوتر: Port Forwarding ← البورت الخارجي %d (TCP) ← %s البورت %d" % (ext_port, lan_ip, int_port))
    if ddns and token and mode != "tunnel":
        try:
            ok = (ops.get("duck") or duckdns_update)(ddns, token, pub)
            rep["steps"].append("الاسم الثابت %s: %s" % (ddns, "تم التحديث" if ok else "تعذّر التحديث"))
        except ValueError as e:
            rep["steps"].append(str(e))
    host = rep["address"] or ((ddns.strip().lower().replace(".duckdns.org", "") + ".duckdns.org") if ddns else pub)
    if not host:
        rep["steps"].append("تعذّر معرفة عنوان الإنترنت — تأكد أن السيرفر متصل بالإنترنت"); return rep
    rep["address"] = "%s:%d" % (host, ext_port)
    repo.set_setting("mobile_external", rep["address"]); repo.set_setting("mobile_public", "1")
    repo.set_setting("ext_on", "1"); repo.set_setting("ext_mode", mode); repo.set_setting("ext_port", ext_port)
    repo.set_setting("ext_ddns", ddns.strip()); repo.set_setting("ext_last", json.dumps({k: rep[k] for k in ("public", "address", "mode")}))
    rep["ok"] = True
    return rep


def disable(repo, ops=None):
    ops = ops or {}
    try:
        u = json.loads(repo.setting("ext_upnp", "") or "{}")
        if u.get("url"):
            (ops.get("delete") or (lambda: delete_mapping(u["url"], u["st"], u["port"])))()
    except Exception:
        pass
    for k, v in (("ext_on", "0"), ("mobile_public", "0"), ("ext_upnp", "")):
        repo.set_setting(k, v)
    return True


def renew(repo, ops=None):
    """كل ساعة: يجدّد فتح البورت على الراوتر ويحدّث الاسم الثابت لو تغيّر عنوان الإنترنت."""
    ops = ops or {}
    if repo.setting("ext_on", "0") != "1":
        return None
    out = {}
    try:
        u = json.loads(repo.setting("ext_upnp", "") or "{}")
        if u.get("url") and ("add" in ops or lan_http_url(u["url"])):       # 100.29.2: رابط من القاعدة المشتركة — داخلي فقط
            (ops.get("add") or (lambda: add_mapping(u["url"], u["st"], u["port"], u["lan"], int(repo.num_setting("mobile_port", 8787)))))()
            out["upnp"] = True
    except Exception:
        out["upnp"] = False
    pub = (ops.get("public_ip") or public_ip)()
    last = json.loads(repo.setting("ext_last", "{}") or "{}")
    if pub and pub != last.get("public"):
        out["ip_changed"] = (last.get("public"), pub)
        last["public"] = pub; repo.set_setting("ext_last", json.dumps(last))
        tok = repo.secret("ddns_token") if hasattr(repo, "secret") else ""
        if repo.setting("ext_ddns", "") and tok:
            try:
                (ops.get("duck") or duckdns_update)(repo.setting("ext_ddns", ""), tok, pub)
            except Exception:
                pass
    return out


def test_reach(address, probe=None):
    """فحص من الإنترنت (عبر العنوان الخارجي). بعض الراوترات لا تسمح بالفحص من داخل الشبكة — جرّب من بيانات الجوال."""
    host, _, port = str(address).rpartition(":")
    try:
        a = time.perf_counter()
        ok = (probe or (lambda h, p: socket.create_connection((h, p), timeout=5).close() or True))(host, int(port))
        return bool(ok), round((time.perf_counter() - a) * 1000)
    except Exception:
        return False, None
