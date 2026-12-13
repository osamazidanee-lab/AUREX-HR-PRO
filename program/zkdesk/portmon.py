# -*- coding: utf-8 -*-
"""100.21.0 — مراقبة البورتات والحماية على السيرفر.

يفحص كل البورتات المفتوحة (TCP تستمع + UDP) ومين البرنامج اللي فاتحها، ويقارنها بقواعد جدار حماية ويندوز ليعرف
مين بيقدر يوصلها: هذا الجهاز فقط / الشبكة المحلية / الكل / مغلق. يصنّف الخطورة (عالية/متوسطة/آمن) بقائمة
معروفة لأخطر بورتات ويندوز، ويعدّلها بضغطة: إغلاق، تقييد للشبكة المحلية، السماح لعنوان محدد — مع تراجع لكل تغيير.
بورتات البرنامج نفسه (SQL، الاكتشاف، الجوال) محمية من الإغلاق حتى لا ينقطع الاتصال."""
import json
import subprocess
import sys

from . import netsys

GROUP = "AUREX HR PRO Guard"
HIGH, MED, LOW, SAFE, INFO = "bad", "warn", "low", "ok", "info"

# البورت: (الخدمة، الخطورة لو مكشوف للكل، الشرح)
KNOWN = {
    3389: ("سطح المكتب البعيد (RDP)", HIGH, "أكثر بورت يُخترق في ويندوز — أغلقه أو قيّده"),
    445: ("مشاركة الملفات (SMB)", HIGH, "فيروسات الفدية تنتشر منه"),
    139: ("NetBIOS (مشاركة قديمة)", HIGH, "قديم وغير آمن"),
    137: ("NetBIOS أسماء", MED, "يكشف أسماء الأجهزة"),
    138: ("NetBIOS بيانات", MED, "قديم"),
    135: ("خدمة ويندوز RPC", MED, "قيّده للشبكة المحلية"),
    1434: ("SQL Browser", HIGH, "يكشف أسماء القواعد — لا داعي له"),
    1433: ("SQL Server (المنفذ الافتراضي)", MED, "منفذ معروف — غيّره من «حماية السيرفر»"),
    5985: ("التحكم البعيد WinRM", MED, "غير مستخدم غالباً"),
    5986: ("التحكم البعيد WinRM (https)", MED, "غير مستخدم غالباً"),
    21: ("FTP", HIGH, "نقل ملفات بلا تشفير"),
    23: ("Telnet", HIGH, "تحكم بلا تشفير"),
    5900: ("VNC", HIGH, "تحكم بعيد — غالباً بلا حماية قوية"),
    3306: ("MySQL", MED, "قاعدة بيانات مكشوفة"),
    80: ("خادم ويب (http)", MED, "بلا تشفير"),
    443: ("خادم ويب (https)", LOW, ""),
    8080: ("خادم ويب بديل", MED, ""),
    1900: ("اكتشاف الأجهزة SSDP", LOW, ""),
    5353: ("اكتشاف الأجهزة mDNS", LOW, ""),
    5355: ("LLMNR", LOW, ""),
    7680: ("تحديثات ويندوز (توزيع)", LOW, ""),
}
LEVEL_ORDER = {HIGH: 0, MED: 1, LOW: 2, INFO: 3, SAFE: 4}

SCAN_PS = r"""
$ErrorActionPreference = 'SilentlyContinue'
[Console]::OutputEncoding = [Text.Encoding]::UTF8
$procs = @{}; Get-Process | ForEach-Object { $procs[$_.Id] = $_.ProcessName }
$ports = @()
Get-NetTCPConnection -State Listen | ForEach-Object { $ports += [pscustomobject]@{p='TCP'; port=$_.LocalPort; addr=$_.LocalAddress; proc=$procs[[int]$_.OwningProcess]} }
Get-NetUDPEndpoint | ForEach-Object { $ports += [pscustomobject]@{p='UDP'; port=$_.LocalPort; addr=$_.LocalAddress; proc=$procs[[int]$_.OwningProcess]} }
$pf = @{}; Get-NetFirewallPortFilter -All | ForEach-Object { $pf[$_.InstanceID] = $_ }
$af = @{}; Get-NetFirewallAddressFilter -All | ForEach-Object { $af[$_.InstanceID] = $_ }
$rules = @()
Get-NetFirewallRule -All | Where-Object { $_.Direction -eq 'Inbound' -and $_.Enabled -eq 'True' } | ForEach-Object {
  $p = $pf[$_.InstanceID]; $a = $af[$_.InstanceID]
  $rules += [pscustomobject]@{n=$_.DisplayName; id=$_.InstanceID; act=[string]$_.Action; prof=[string]$_.Profile; proto=[string]$p.Protocol;
    lp=(@($p.LocalPort) -join ','); ra=(@($a.RemoteAddress) -join ',')}
}
[pscustomobject]@{ports=$ports; rules=$rules} | ConvertTo-Json -Depth 4 -Compress
"""


def _run_ps(script, timeout=60):
    p = subprocess.run(["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", script], capture_output=True, timeout=timeout,
                       creationflags=0x08000000 if sys.platform == "win32" else 0)
    return p.stdout.decode("utf-8", "ignore")


def raw_scan(runner=None):
    if sys.platform != "win32" and runner is None:
        return {"ports": [], "rules": []}
    out = (runner or _run_ps)(SCAN_PS)
    try:
        d = json.loads(out.strip() or "{}")
    except ValueError:
        return {"ports": [], "rules": []}
    for k in ("ports", "rules"):
        v = d.get(k) or []
        d[k] = v if isinstance(v, list) else [v]
    return d


def _port_match(lp, port):
    lp = str(lp or "").strip()
    if not lp or lp.lower() == "any":
        return "any"
    for part in lp.split(","):
        part = part.strip()
        if "-" in part:
            a, _, b = part.partition("-")
            if a.isdigit() and b.isdigit() and int(a) <= port <= int(b):
                return "port"
        elif part.isdigit() and int(part) == port:
            return "port"
    return ""


def _scope(ra):
    r = str(ra or "").strip().lower()
    if not r or r == "any" or r == "*":
        return "all"
    parts = [x.strip() for x in r.split(",") if x.strip()]
    if all(x in ("localsubnet", "localsubnet6") or netsys.is_private(x.split("/")[0].split("-")[0]) for x in parts):
        return "lan"
    return "ip"


def protected_ports(sql_port=None, mobile_port=None):
    return {p for p in (sql_port, 47431, 47432, mobile_port) if p}


def analyze(raw, sql_port=None, mobile_port=None, ext_port=None):
    """← قائمة بورتات مرتبة بالخطورة: {proto, port, procs, exposure, rules, level, service, note, protected}"""
    prot = protected_ports(sql_port, mobile_port)
    agg = {}
    for p in raw.get("ports", []):
        try:
            key = (str(p.get("p", "TCP")).upper(), int(p.get("port")))
        except (TypeError, ValueError):
            continue
        a = agg.setdefault(key, {"addrs": set(), "procs": set()})
        a["addrs"].add(str(p.get("addr", ""))); a["procs"].add(str(p.get("proc") or "?"))
    out = []
    for (proto, port), a in agg.items():
        local = all(x in ("127.0.0.1", "::1") for x in a["addrs"])
        if proto == "UDP" and port > 49151 and port not in KNOWN:
            continue                                                # منافذ UDP مؤقتة للبرامج (اتصالات صادرة)
        rules = [r for r in raw.get("rules", []) if str(r.get("proto", "")).upper() in (proto, "ANY", "")
                 and _port_match(r.get("lp"), port) == "port"]
        blocked = any(str(r.get("act")).lower() == "block" for r in rules)
        allow = [r for r in rules if str(r.get("act")).lower() == "allow"]
        scopes = {_scope(r.get("ra")) for r in allow}
        if local:
            exposure = "local"
        elif blocked:
            exposure = "blocked"
        elif "all" in scopes:
            exposure = "all"
        elif "ip" in scopes:
            exposure = "ip"
        elif "lan" in scopes:
            exposure = "lan"
        else:
            exposure = "closed"                                     # لا قاعدة سماح = الجدار الناري يمنعه افتراضياً
        service, risk, note = KNOWN.get(port, ("", MED, ""))
        procs = ", ".join(sorted(a["procs"]))
        if not service:
            service = procs
        if port == sql_port:
            service, risk, note = "SQL Server (AUREX)", LOW if port != 1433 else MED, "منفذ البرنامج"
        elif port == 47431:
            service, risk, note = "اكتشاف السيرفر (AUREX)", LOW, "رد موقّع"
        elif port == mobile_port:
            service, risk, note = "خادم تطبيق الجوال (AUREX)", LOW, "مشفّر TLS وموقّع"
        if exposure in ("local", "blocked", "closed"):
            level = SAFE
        elif exposure == "lan":
            level = SAFE if risk in (LOW,) or port in prot else (MED if risk == HIGH else LOW)
        elif exposure == "ip":
            level = SAFE if risk == LOW else LOW
        else:
            level = risk if risk != LOW else (SAFE if port in prot else LOW)
        if port == ext_port and exposure == "all":
            level = SAFE
        out.append({"proto": proto, "port": port, "procs": procs, "exposure": exposure, "level": level, "service": service,
                    "note": note, "protected": port in prot, "rules": [r.get("n") for r in allow][:6]})
    out.sort(key=lambda x: (LEVEL_ORDER.get(x["level"], 9), x["port"]))
    return out


EXPO_AR = {"local": "هذا الجهاز فقط", "blocked": "مغلق", "closed": "مغلق (الجدار الناري)", "lan": "الشبكة المحلية", "ip": "عناوين محددة", "all": "الكل"}


def summary(items):
    return {"open": len(items), "high": sum(1 for i in items if i["level"] == HIGH), "med": sum(1 for i in items if i["level"] == MED),
            "lan": sum(1 for i in items if i["exposure"] == "lan"), "all": sum(1 for i in items if i["exposure"] == "all"),
            "score": max(0, 100 - 15 * sum(1 for i in items if i["level"] == HIGH) - 5 * sum(1 for i in items if i["level"] == MED))}


# ------------------------------------------------------------------ الإجراءات (سكربت واحد بصلاحية مدير)
def _q(s):
    return str(s).replace("'", "''")


def action_script(actions, status="__STATUS__"):
    """actions: [{"op": close|restrict|allow_ip|undo, "proto", "port", "ip"?}]"""
    lines = ["$ErrorActionPreference = 'Continue'", "$st = '%s'" % _q(status),
             "function S($t) { Add-Content -Path $st -Value $t -Encoding UTF8 }", "$errs = @()"]
    n = max(1, len(actions))
    for i, a in enumerate(actions):
        proto, port = str(a["proto"]).upper(), int(a["port"])
        if proto not in ("TCP", "UDP"):                                  # 100.29.2: لا نص حر داخل سكربت المدير
            raise ValueError("بروتوكول غير صالح")
        name = "AUREX Block %s %d" % (proto, port)
        lines.append("S '%d|%s %d'" % (int(10 + 80 * i / n), _q(a["op"]), port))
        match = ("Get-NetFirewallPortFilter -All | Where-Object { $_.Protocol -eq '%s' -and (@($_.LocalPort) -contains '%d') } | Get-NetFirewallRule | "
                 "Where-Object { $_.Direction -eq 'Inbound' -and $_.Action -eq 'Allow' -and $_.Group -ne '%s' }" % (proto, port, GROUP))
        if a["op"] == "close":
            lines.append("try { Remove-NetFirewallRule -DisplayName '%s' -ErrorAction SilentlyContinue; New-NetFirewallRule -DisplayName '%s' -Group '%s' "
                         "-Direction Inbound -Action Block -Protocol %s -LocalPort %d | Out-Null } catch { $errs += '%d: ' + $_.Exception.Message }" % (name, name, GROUP, proto, port, port))
        elif a["op"] == "restrict":
            lines.append("try { %s | Get-NetFirewallAddressFilter | Set-NetFirewallAddressFilter -RemoteAddress LocalSubnet } catch { $errs += '%d: ' + $_.Exception.Message }" % (match, port))
        elif a["op"] == "allow_ip":
            ip = str(a.get("ip", "")).strip()
            lines.append("try { %s | Get-NetFirewallAddressFilter | Set-NetFirewallAddressFilter -RemoteAddress '%s' } catch { $errs += '%d: ' + $_.Exception.Message }" % (match, _q(ip), port))
        elif a["op"] == "undo":
            lines.append("try { Remove-NetFirewallRule -DisplayName '%s' -ErrorAction SilentlyContinue; %s | Get-NetFirewallAddressFilter | Set-NetFirewallAddressFilter -RemoteAddress Any } "
                         "catch { $errs += '%d: ' + $_.Exception.Message }" % (name, match, port))
    lines.append("if ($errs.Count -gt 0) { S ('FAIL|' + ($errs -join ' ; ')) } else { S 'DONE|' }")
    return "\n".join(lines)


def validate(actions, sql_port=None, mobile_port=None):
    """يمنع إغلاق بورتات البرنامج نفسه، ويتحقق من العنوان."""
    prot = protected_ports(sql_port, mobile_port); out = []
    for a in actions:
        if a["op"] not in ("close", "restrict", "allow_ip", "undo"):
            continue
        if str(a.get("proto", "")).upper() not in ("TCP", "UDP"):     # 100.29.2: يُكتب داخل سكربت PowerShell بصلاحية مدير
            raise ValueError("بروتوكول غير صالح للبورت %s" % a.get("port"))
        try:
            if not 0 < int(a["port"]) < 65536:
                raise ValueError
        except (TypeError, ValueError, KeyError):
            raise ValueError("رقم بورت غير صالح")
        if int(a["port"]) in prot and a["op"] in ("close", "allow_ip"):
            raise ValueError("البورت %s يستخدمه البرنامج — لا يمكن إغلاقه (قيّده للشبكة المحلية بدلاً من ذلك)" % a["port"])
        if a["op"] == "allow_ip":
            import ipaddress
            try:
                ipaddress.ip_network(str(a.get("ip", "")).strip(), strict=False)
            except ValueError:
                raise ValueError("عنوان غير صالح للبورت %s" % a["port"])
        out.append(a)
    return out


def fix_all_actions(items):
    """«إغلاق كل البورتات الخطرة»: الخطر العالي يُغلق (أو يُقيَّد لو هو مشاركة ملفات/RPC يحتاجها ويندوز داخلياً)، والمتوسط يُقيَّد."""
    acts = []
    for i in items:
        if i["protected"] or i["level"] not in (HIGH, MED):
            continue
        op = "restrict" if (i["level"] == MED or i["port"] in (445, 139, 135)) else "close"
        acts.append({"op": op, "proto": i["proto"], "port": i["port"]})
    return acts


# ------------------------------------------------------------------ مراقبة دورية
def watch(repo, items, notify=None):
    """يقارن بآخر فحص: بورت جديد مكشوف للشبكة/الكل ← تنبيه. يرجع قائمة الجديد."""
    try:
        known = set(json.loads(repo.setting("ports_known", "[]") or "[]"))
    except ValueError:
        known = set()
    cur = {"%s/%d" % (i["proto"], i["port"]) for i in items if i["exposure"] in ("lan", "all", "ip")}
    new = sorted(cur - known) if known else []
    repo.set_setting("ports_known", json.dumps(sorted(cur)))
    sm = summary(items)
    repo.set_setting("ports_risk", sm["high"] + sm["med"])
    if new and notify:
        det = {"%s/%d" % (i["proto"], i["port"]): i for i in items}
        notify("انفتح بورت جديد على السيرفر", "، ".join("%s (%s)" % (k, det[k]["service"] or det[k]["procs"]) for k in new))
    return new
