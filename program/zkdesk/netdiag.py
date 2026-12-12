# -*- coding: utf-8 -*-
"""100.18.0 — فحص الاتصال بين الأجهزة وسرعة الشبكة (يظهر فقط بعد تحويل النسخة إلى شبكة: رئيسي/فرعي).

كل شيء محلي — لا يتصل بأي موقع خارجي. يقيس:
  • زمن الوصول للسيرفر (TCP على منفذ SQL) + الثبات (التذبذب) + فقد الحزم.
  • زمن استعلام فعلي ذهاباً وإياباً على SQL Server.
  • سرعة نقل البيانات الفعلية من السيرفر (MB/s و Mbps).
  • على السيرفر: يصل لكل جهاز فرعي متصل (ping) ويعرض زمنه وآخر نبضة له.
منطق بلا واجهة، قابل للاختبار."""
import re
import subprocess
import sys
import time

from . import netsys

# حدود التقييم (شبكة محلية LAN)
LAT_GOOD, LAT_OK, LAT_SLOW = 3.0, 15.0, 60.0          # ms
MBPS_GOOD, MBPS_OK, MBPS_SLOW = 30.0, 8.0, 2.0         # MB/s


def stats(samples):
    """[ms أو None] ← {min, avg, max, jitter, loss, n}"""
    ok = [s for s in samples if s is not None]
    n = len(samples) or 1
    if not ok:
        return {"min": None, "avg": None, "max": None, "jitter": None, "loss": 100.0, "n": len(samples)}
    avg = sum(ok) / len(ok)
    jit = sum(abs(a - b) for a, b in zip(ok, ok[1:])) / max(1, len(ok) - 1)
    return {"min": round(min(ok), 1), "avg": round(avg, 1), "max": round(max(ok), 1), "jitter": round(jit, 1),
            "loss": round(100.0 * (n - len(ok)) / n, 1), "n": len(samples)}


def grade_latency(ms):
    if ms is None:
        return "bad", "لا يرد"
    if ms <= LAT_GOOD:
        return "ok", "ممتاز"
    if ms <= LAT_OK:
        return "ok", "جيد"
    if ms <= LAT_SLOW:
        return "warn", "بطيء"
    return "bad", "بطيء جداً"


def grade_speed(mbs):
    if mbs is None:
        return "info", "—"
    if mbs >= MBPS_GOOD:
        return "ok", "ممتازة"
    if mbs >= MBPS_OK:
        return "ok", "جيدة"
    if mbs >= MBPS_SLOW:
        return "warn", "ضعيفة"
    return "bad", "ضعيفة جداً"


# ------------------------------------------------------------------ القياسات
def tcp_samples(host, port, n=10, timeout=1.5, probe=None, pause=0.05):
    from .health import tcp_ms
    probe = probe or tcp_ms
    out = []
    for i in range(n):
        out.append(probe(host, port, timeout))
        if pause and i < n - 1:
            time.sleep(pause)
    return out


def sql_samples(db, n=20):
    out = []
    for _ in range(n):
        a = time.perf_counter()
        try:
            db.one("SELECT 1 AS x")
            out.append((time.perf_counter() - a) * 1000.0)
        except Exception:
            out.append(None)
    return out


def throughput(db, mb=4):
    """سرعة نقل فعلية: يسحب mb ميجابايت من السيرفر ← MB/s (None على SQLite المحلية)."""
    if db.kind != "mssql":
        return None
    a, got = time.perf_counter(), 0
    for _ in range(max(1, int(mb))):
        r = db.one("SELECT REPLICATE(CONVERT(VARCHAR(MAX), 'x'), 1048576) AS b")
        got += len((r or {}).get("b") or "")
    dt = max(1e-6, time.perf_counter() - a)
    return round(got / 1048576.0 / dt, 1)


def ping(host, count=3, runner=None):
    """زمن ping (ICMP) لجهاز على الشبكة ← [ms أو None] — يعمل على ويندوز بأي لغة."""
    if not host:
        return [None] * count
    if runner is None:
        if sys.platform == "win32":
            args = ["ping", "-n", str(count), "-w", "1000", host]
        else:
            args = ["ping", "-c", str(count), "-W", "1", host]
        try:
            kw = {"creationflags": 0x08000000} if sys.platform == "win32" else {}
            p = subprocess.run(args, capture_output=True, timeout=count * 2 + 4, **kw)
            txt = p.stdout.decode("latin-1")            # نقرأ الأرقام وTTL فقط — أي لغة لويندوز تنفع
        except Exception:
            return [None] * count
    else:
        txt = runner(host, count)
    vals = parse_ping(txt)[:count]
    return vals + [None] * (count - len(vals))


def parse_ping(txt):
    """أزمنة الردود من مخرجات ping (ويندوز بأي لغة، أو لينكس)."""
    out = []
    for line in txt.splitlines():
        up = line.upper()
        if "TTL=" not in up:
            continue
        m = re.search(r"TIME\s*[=<]\s*([0-9]+(?:\.[0-9]+)?)", up)
        if m:
            v = float(m.group(1))
        else:                                      # ويندوز عربي: «البايت=32 الوقت<1 مللي ث TTL=128»
            nums = re.findall(r"[=<]\s*([0-9]+(?:\.[0-9]+)?)", line[:up.index("TTL=")])
            if not nums:
                continue
            v = float(nums[-1])
        out.append(max(v, 0.5))
    return out


def server_target(conn_file):
    """(host, port) للسيرفر من إعداد هذا الجهاز."""
    sv = netsys.normalize_server(netsys.read_conf(conn_file).get("server", ""))
    if not sv:
        return None, None
    h, p = netsys._hostport(sv)
    if h in (".", "(local)", "localhost") or h.lower() == netsys.hostname().lower():
        h = "127.0.0.1"
    return h, p or netsys.SQL_PORT


# ------------------------------------------------------------------ الفحص الكامل
def run(db, conn_file, my_role, deep=False, probe=None, pinger=None, clients_fn=None):
    """يرجع تقرير الشبكة: {role, server, tcp, sql, speed, devices:[...], advice:[...], score}"""
    rep = {"role": my_role, "server": "", "tcp": None, "sql": None, "speed": None, "devices": [], "advice": []}
    host, port = server_target(conn_file)
    rep["server"] = "%s:%s" % (host, port) if host else ""
    if host:
        rep["tcp"] = stats(tcp_samples(host, port, 20 if deep else 10, probe=probe))
    rep["sql"] = stats(sql_samples(db, 40 if deep else 20))
    try:
        rep["speed"] = throughput(db, 8 if deep else 4)
    except Exception:
        rep["speed"] = None
    me = netsys.hostname().lower()
    rows = (clients_fn or netsys.clients)(db)
    for c in rows:
        d = {"host": c.get("host", ""), "role": c.get("role", ""), "ip": c.get("ip", ""), "site": c.get("site", ""),
             "user": c.get("usr", ""), "version": c.get("version", ""), "last_seen": str(c.get("last_seen", ""))[:19],
             "online": bool(c.get("online")), "me": str(c.get("host", "")).lower() == me, "ping": None}
        if d["online"] and not d["me"] and d["ip"]:
            d["ping"] = stats(ping(d["ip"], 4 if deep else 3, runner=pinger))
        rep["devices"].append(d)
    rep["advice"] = advice(rep)
    rep["score"] = score(rep)
    return rep


def advice(rep):
    out = []
    t, s, sp = rep.get("tcp"), rep.get("sql"), rep.get("speed")
    if t and t["loss"] >= 100:
        out.append("السيرفر لا يرد على المنفذ: تأكد أن جهاز السيرفر شغّال، وأن الجدار الناري يسمح بالمنفذ 1433، وأن العنوان صحيح.")
    elif t and t["loss"] > 0:
        out.append("يوجد فقد في الاتصال (%.0f%%): غالباً كابل شبكة تالف أو واي فاي ضعيف — استخدم كابل مباشر للسيرفر والأجهزة الثابتة." % t["loss"])
    if t and t["avg"] is not None and t["avg"] > LAT_OK:
        out.append("زمن الوصول للسيرفر مرتفع (%.0f ms): الجهاز على واي فاي ضعيف أو عبر الإنترنت/VPN. على الشبكة المحلية السليمة يكون أقل من 3 ms." % t["avg"])
    if t and t["jitter"] is not None and t["jitter"] > 10:
        out.append("الاتصال غير ثابت (تذبذب %.0f ms): أبعد الجهاز عن مصادر التشويش أو استخدم كابل." % t["jitter"])
    if s and s["avg"] is not None and t and t["avg"] is not None and s["avg"] > t["avg"] * 4 + 20:
        out.append("الشبكة سليمة لكن SQL Server بطيء الرد: افتح «فحص قاعدة SQL Server» واضغط «إصلاح وتسريع».")
    if sp is not None and sp < MBPS_OK:
        out.append("سرعة نقل البيانات ضعيفة (%.1f MB/s): تأكد أن كرت الشبكة والسويتش 1 جيجابت، وأن الكابل Cat6/Cat5e." % sp)
    bad = [d["host"] for d in rep.get("devices", []) if d["online"] and d.get("ping") and d["ping"]["loss"] >= 100]
    if bad:
        out.append("أجهزة متصلة بالبرنامج لكنها لا ترد على ping (قد يكون الجدار الناري يمنع ping فقط): %s" % "، ".join(bad))
    if not out:
        out.append("الشبكة والاتصال بالسيرفر ممتازة ✔")
    return out


def score(rep):
    sc = 100.0
    t, s, sp = rep.get("tcp"), rep.get("sql"), rep.get("speed")
    if t:
        if t["loss"] >= 100:
            return 0
        sc -= min(40, t["loss"] * 2)
        if t["avg"] is not None:
            sc -= 0 if t["avg"] <= LAT_GOOD else (10 if t["avg"] <= LAT_OK else (25 if t["avg"] <= LAT_SLOW else 40))
    if s and s["avg"] is not None and s["avg"] > 40:
        sc -= 15
    if sp is not None:
        sc -= 0 if sp >= MBPS_GOOD else (5 if sp >= MBPS_OK else (15 if sp >= MBPS_SLOW else 25))
    return max(0, int(round(sc)))
