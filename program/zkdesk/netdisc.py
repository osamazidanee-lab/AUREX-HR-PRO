# -*- coding: utf-8 -*-
"""100.19.0 — اكتشاف السيرفر تلقائياً لو تغيّر عنوانه (IP) على الشبكة.

السيرفر الرئيسي يرد على نداء UDP (منفذ 47431) داخل الشبكة المحلية فقط. الرد موقّع بمفتاح مشتق من مفتاح القاعدة
(موجود فقط عند الأجهزة المربوطة فعلاً)، فلا يستطيع أي جهاز غريب انتحال السيرفر وسرقة بيانات الدخول.
الجهاز الفرعي: لو فشل الاتصال بالعنوان المحفوظ ← يجرّب اسم جهاز السيرفر (DNS) ← ثم نداء الشبكة ← يحدّث العنوان
ويعيد الاتصال بلا أي تدخل."""
import hashlib
import hmac
import json
import os
import socket
import threading
import time

from . import netsys

PORT = 47431
MAGIC = b"AUREXDISC1"


def disc_key(master_key):
    return hmac.new(master_key, b"aurex-discovery-v1", hashlib.sha256).digest()


def _sign(k, nonce, body):
    return hmac.new(k, nonce.encode() + b"|" + body.encode("utf-8"), hashlib.sha256).hexdigest()


def make_reply(master_key, nonce, database, host=None, ips=None, port=netsys.SQL_PORT):
    body = json.dumps({"host": host or netsys.hostname(), "ips": ips if ips is not None else netsys.lan_ips(), "port": port, "db": database},
                      sort_keys=True, ensure_ascii=False)
    return json.dumps({"b": body, "m": _sign(disc_key(master_key), nonce, body)}).encode("utf-8")


def read_reply(master_key, nonce, data):
    """يتحقق من توقيع الرد ← dict أو None."""
    try:
        d = json.loads(data.decode("utf-8"))
        if not hmac.compare_digest(d["m"], _sign(disc_key(master_key), nonce, d["b"])):
            return None
        return json.loads(d["b"])
    except Exception:
        return None


# ------------------------------------------------------------------ السيرفر: الرد على النداء
class Responder:
    def __init__(self, master_key, database, port=PORT, sql_port=None):
        self.key, self.db, self.port, self.sql_port = master_key, database, port, sql_port
        self.sock, self.alive = None, False

    def start(self):
        try:
            s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
            s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            s.bind(("", self.port)); s.settimeout(1.0)
        except OSError:
            return False
        self.sock, self.alive = s, True
        threading.Thread(target=self._loop, daemon=True).start()
        return True

    def _loop(self):
        while self.alive:
            try:
                data, addr = self.sock.recvfrom(512)
            except socket.timeout:
                continue
            except OSError:
                break
            try:
                if not netsys.is_private(addr[0]):
                    continue                                  # داخل الشبكة المحلية فقط
                parts = data.split(b"|")
                if len(parts) != 3 or parts[0] != MAGIC:
                    continue
                nonce, db = parts[1].decode("ascii")[:40], parts[2].decode("utf-8", "ignore")[:128]
                if db != self.db:
                    continue
                sp = self.sql_port() if callable(self.sql_port) else netsys.SQL_PORT      # 100.20.0: المنفذ الحالي (لو غيّرته)
                self.sock.sendto(make_reply(self.key, nonce, self.db, port=sp), addr)
            except Exception:
                continue

    def stop(self):
        self.alive = False
        try:
            self.sock.close()
        except Exception:
            pass


# ------------------------------------------------------------------ الجهاز الفرعي: البحث
def _broadcasts():
    out = ["255.255.255.255"]
    for ip in netsys.lan_ips():
        p = ip.split(".")
        if len(p) == 4:
            out.append(".".join(p[:3] + ["255"]))
    return list(dict.fromkeys(out))


def broadcast_find(master_key, database, wait=2.0, port=PORT, targets=None):
    """ينادي على الشبكة ← [{host, ips, port, db}] الردود الموقّعة الصحيحة فقط."""
    nonce = os.urandom(8).hex()
    found = []
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.setsockopt(socket.SOL_SOCKET, socket.SO_BROADCAST, 1); s.settimeout(0.3)
    except OSError:
        return found
    msg = MAGIC + b"|" + nonce.encode() + b"|" + database.encode("utf-8")
    try:
        for t in (targets or _broadcasts()):
            try:
                s.sendto(msg, (t, port))
            except OSError:
                pass
        end = time.time() + wait
        while time.time() < end:
            try:
                data, addr = s.recvfrom(4096)
            except socket.timeout:
                continue
            except OSError:
                break
            r = read_reply(master_key, nonce, data)
            if r and r.get("db") == database:
                r["from"] = addr[0]
                if r not in found:
                    found.append(r)
    finally:
        s.close()
    return found


def rediscover(conn_file, master_key, probe=None, finder=None, resolver=None):
    """لو العنوان المحفوظ لا يرد: يجد العنوان الجديد للسيرفر ويحفظه. يرجع العنوان الجديد أو None."""
    probe = probe or (lambda h, p: netsys.test_tcp(h, p, 2))
    cfg = netsys.read_conf(conn_file)
    if cfg.get("kind") == "sqlite" or cfg.get("role") != "branch":
        return None
    old = netsys.normalize_server(cfg.get("server", ""))
    oh, op = netsys._hostport(old)
    port = op or netsys.SQL_PORT
    if oh and probe(oh, port):
        return None                                           # العنوان المحفوظ يعمل
    cands = []
    main = (cfg.get("main") or "").strip()
    # 100.29.2 (أمان): الردود الموقّعة أولاً، وبالعناوين الموقّعة داخل الرد فقط. قبل هذا كان عنوان المُرسِل (from) — وهو
    # غير موقّع — يُجرَّب قبلها: جهاز غريب على الشبكة يرى النداء (بث عام)، يطلب رداً موقّعاً من السيرفر الحقيقي بنفس
    # الرقم العشوائي ثم يعيد إرساله من عنوانه هو، فيتحوّل الجهاز الفرعي إليه ويرسل له حساب SQL وكلمة سره.
    # واسم الجهاز (DNS/LLMNR — يمكن انتحاله على الشبكة) يُجرَّب بعد الردود الموقّعة لا قبلها.
    replies = (finder or broadcast_find)(master_key, cfg.get("database", ""))
    replies.sort(key=lambda r: 0 if main and r.get("host", "").lower() == main.lower() else 1)   # الموقّع من نفس السيرفر أولاً
    for r in replies:
        signed = [str(x) for x in (r.get("ips") or []) if x]
        try:
            rp = int(r.get("port") or port)
        except (TypeError, ValueError):
            rp = port
        if r.get("from") and str(r.get("from")) in signed:
            cands.append((str(r.get("from")), rp))
        for ip in signed:
            cands.append((ip, rp))
    # 100.32.2: العناوين المحفوظة من رمز الربط (مشفّر بالرقم السري، أصدره السيرفر نفسه) — منها العنوان الخارجي/VPN
    # للفروع البعيدة الذي لا يصله النداء العام. قبل هذا كانت تُحفظ ولا تُجرَّب أبداً بعد الربط.
    for s in cfg.get("servers") or []:
        h, p2 = netsys._hostport(netsys.normalize_server(s))
        if h:
            cands.append((h, p2 or port))
    if main:
        try:
            cands.append(((resolver or socket.gethostbyname)(main), port))
        except OSError:
            pass
    for ip, p in dict.fromkeys(cands):
        if ip != oh and probe(ip, p):
            new = "%s,%d" % (ip, p)
            cfg["server"] = new; cfg["server_prev"] = old
            netsys.write_conf(conn_file, cfg)
            return new
    return None
