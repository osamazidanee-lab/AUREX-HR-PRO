# -*- coding: utf-8 -*-
"""100.20.0 — حماية الشبكة والمنافذ من داخل البرنامج (السيرفر الرئيسي).

طبقات الحماية:
  • منفذ SQL Server ثابت تختاره أنت بدل 1433 المعروف (أقل عرضة للمسح الآلي)، والمنافذ المتغيّرة مطفأة.
  • الجدار الناري: منفذ SQL يُفتح لأجهزة نفس الشبكة المحلية فقط (LocalSubnet) وعلى الشبكات الخاصة/النطاق فقط — لا للإنترنت ولا الشبكات العامة.
  • إيقاف SQL Browser (منفذ 1434) — لا داعي له مع المنفذ الثابت، ويكشف أسماء القواعد لأي أحد.
  • إيقاف xp_cmdshell (تنفيذ أوامر النظام من داخل SQL) — أخطر ثغرة لو تسرّبت كلمة سر.
  • الاتصال مشفّر (ODBC 17/18: Encrypt=yes)، وحساب البرنامج بكلمة سر عشوائية مشفّرة بمفتاح القاعدة.
  • رد اكتشاف السيرفر موقّع (لا انتحال)، وخادم الجوال موقّع بالتوقيع HMAC.
بعد تغيير المنفذ: السيرفر يحدّث إعداده، والأجهزة الفرعية تكتشف المنفذ الجديد تلقائياً (رد الاكتشاف الموقّع)."""
import re

from . import netsys, health

OK, WARN, BAD, INFO = health.OK, health.WARN, health.BAD, health.INFO
G = "حماية الشبكة والمنافذ"
RESERVED = {21, 22, 23, 25, 53, 80, 110, 135, 139, 143, 443, 445, 1434, 3306, 3389, 5432, 5985, 5986, 8080, 8443, 47431, 47432}


def sql_port(conn_file):
    return netsys.conf_port(conn_file)


def check_port(port, mobile_port=None):
    try:
        port = int(port)
    except (TypeError, ValueError):
        raise ValueError("رقم المنفذ غير صحيح")
    if not 1024 <= port <= 65535:
        raise ValueError("اختر منفذاً بين 1024 و 65535")
    if port in RESERVED:
        raise ValueError("هذا المنفذ محجوز لخدمة أخرى — اختر غيره")
    if mobile_port and port == int(mobile_port):
        raise ValueError("هذا منفذ خادم الجوال — اختر غيره")
    return port


def set_port_in_conf(conn_file, port):
    """بعد نجاح تغيير المنفذ: يحدّث إعداد السيرفر الرئيسي (العنوان + sql_port)."""
    cfg = netsys.read_conf(conn_file)
    sv = netsys.normalize_server(cfg.get("server", ""))
    if "\\" not in sv and sv:
        h, _ = netsys._hostport(sv)
        cfg["server"] = "%s,%d" % (h, port)
    cfg["sql_port"] = int(port)
    netsys.write_conf(conn_file, cfg)
    return cfg["server"]


def harden_script(port, subnet_only=True, browser_off=True, cmdshell_off=True, status="__STATUS__"):
    q = lambda s: str(s).replace("'", "''")
    remote = "remoteip=localsubnet " if subnet_only else ""
    return "\n".join([
        "$ErrorActionPreference = 'Stop'",
        "$st = '%s'" % q(status),
        "function S($t) { Add-Content -Path $st -Value $t -Encoding UTF8 }",
        "try {",
        "  S '10|تحديد نسخة SQL Server'",
        "  $names = Get-ItemProperty 'HKLM:\\SOFTWARE\\Microsoft\\Microsoft SQL Server\\Instance Names\\SQL'",
        "  $inst = ($names.PSObject.Properties | Where-Object { $_.Name -notlike 'PS*' } | Select-Object -First 1)",
        "  $iname = $inst.Name; $iid = $inst.Value",
        "  $tcp = \"HKLM:\\SOFTWARE\\Microsoft\\Microsoft SQL Server\\$iid\\MSSQLServer\\SuperSocketNetLib\\Tcp\"",
        "  S '25|تثبيت المنفذ %d وإيقاف المنافذ المتغيّرة'" % port,
        "  Set-ItemProperty \"$tcp\" -Name Enabled -Value 1",
        "  Set-ItemProperty \"$tcp\\IPAll\" -Name TcpPort -Value '%d'" % port,
        "  Set-ItemProperty \"$tcp\\IPAll\" -Name TcpDynamicPorts -Value ''",
        "  Get-ChildItem \"$tcp\" | Where-Object { $_.PSChildName -like 'IP*' -and $_.PSChildName -ne 'IPAll' } | ForEach-Object { Set-ItemProperty $_.PSPath -Name TcpDynamicPorts -Value '' -ErrorAction SilentlyContinue }",
        "  S '45|الجدار الناري: الشبكة المحلية فقط'",
        "  netsh advfirewall firewall delete rule name='AUREX HR PRO SQL' | Out-Null",
        "  netsh advfirewall firewall add rule name='AUREX HR PRO SQL' dir=in action=allow protocol=TCP localport=%d %sprofile=private,domain | Out-Null" % (port, remote),
        "  netsh advfirewall firewall delete rule name='AUREX HR PRO Discovery Port' | Out-Null",
        "  netsh advfirewall firewall add rule name='AUREX HR PRO Discovery Port' dir=in action=allow protocol=UDP localport=47431 %sprofile=private,domain | Out-Null" % remote,
    ] + ([
        "  S '55|إيقاف SQL Browser'",
        "  netsh advfirewall firewall delete rule name='AUREX HR PRO SQL Browser' | Out-Null",
        "  Stop-Service SQLBrowser -Force -ErrorAction SilentlyContinue; Set-Service SQLBrowser -StartupType Disabled -ErrorAction SilentlyContinue",
    ] if browser_off else []) + [
        "  S '70|إعادة تشغيل SQL Server'",
        "  $svc = 'MSSQL$' + $iname",
        "  Set-Service $svc -StartupType Automatic",
        "  sc.exe failure $svc reset= 86400 actions= restart/5000/restart/10000/restart/30000 | Out-Null",
        "  Restart-Service $svc -Force",
        "  $ok = $false; for ($i = 0; $i -lt 60; $i++) { try { $c = New-Object Net.Sockets.TcpClient; $c.Connect('127.0.0.1', %d); $c.Close(); $ok = $true; break } catch { Start-Sleep 2 } }" % port,
        "  if (-not $ok) { S 'FAIL|SQL Server لم يرد على المنفذ الجديد'; exit }",
    ] + ([
        "  S '85|إيقاف xp_cmdshell'",
        "  $cn = New-Object System.Data.SqlClient.SqlConnection \"Server=127.0.0.1,%d;Database=master;Integrated Security=True\"" % port,
        "  $cn.Open(); $cm = $cn.CreateCommand()",
        "  $cm.CommandText = \"EXEC sp_configure 'show advanced options',1; RECONFIGURE; EXEC sp_configure 'xp_cmdshell',0; RECONFIGURE;\"",
        "  try { $cm.ExecuteNonQuery() | Out-Null } catch { }",
        "  $cn.Close()",
    ] if cmdshell_off else []) + [
        "  S 'DONE|'",
        "} catch { S ('FAIL|' + $_.Exception.Message) }",
    ])


def firewall_scope(runner=None):
    """(مفتوح؟، للشبكة المحلية فقط؟) لقاعدة منفذ SQL — ويندوز فقط، وإلا (None, None)."""
    import subprocess, sys
    if sys.platform != "win32" and runner is None:
        return None, None
    run_ = runner or (lambda: subprocess.run(["netsh", "advfirewall", "firewall", "show", "rule", "name=AUREX HR PRO SQL", "verbose"],
                                             capture_output=True, timeout=10, creationflags=0x08000000).stdout.decode("latin-1"))
    try:
        out = run_()
    except Exception:
        return None, None
    if "AUREX HR PRO SQL" not in out:
        return False, False
    m = re.search(r"RemoteIP:\s*(\S+)", out, re.I)
    rip = (m.group(1) if m else "Any").lower()
    return True, rip in ("localsubnet",) or (rip != "any" and all(netsys.is_private(x.split("/")[0]) for x in rip.split(",")))


def audit(db, conn_file, mobile_port=None, fw=None, browser=None):
    """قائمة فحوصات الحماية بنفس شكل health."""
    out = []
    p = sql_port(conn_file)
    out.append(health._item("port", G, "منفذ SQL Server", WARN if p == 1433 else OK,
                            "%d — المنفذ الافتراضي المعروف، غيّره لمنفذ خاص" % p if p == 1433 else "%d (منفذ خاص)" % p, "harden" if p == 1433 else ""))
    opened, local = fw if fw is not None else firewall_scope()
    if opened is not None:
        out.append(health._item("firewall", G, "الجدار الناري لمنفذ SQL",
                                OK if (opened and local) else WARN,
                                "مفتوح لأجهزة الشبكة المحلية فقط ✔" if (opened and local) else ("مفتوح لأي عنوان — قيّده بالشبكة المحلية" if opened else "لا توجد قاعدة — الأجهزة الفرعية قد لا تتصل"),
                                "" if (opened and local) else "harden"))
    if browser is None:
        st, run = health.sql_service_state("SQLBrowser")
        browser = run
    if browser is not None:
        out.append(health._item("browser", G, "SQL Browser (منفذ 1434)", WARN if browser else OK,
                                "يعمل — يكشف أسماء القواعد لأي جهاز، لا داعي له مع المنفذ الثابت" if browser else "متوقف ✔", "harden" if browser else ""))
    if db.kind == "mssql":
        try:
            r = db.one("SELECT CAST(value_in_use AS INT) AS v FROM sys.configurations WHERE name='xp_cmdshell'")
            if r is not None:
                v = int(r["v"] or 0)
                out.append(health._item("cmdshell", G, "تنفيذ أوامر النظام من SQL (xp_cmdshell)", BAD if v else OK, "مفعّل — خطر عالٍ" if v else "مطفأ ✔", "harden" if v else ""))
        except Exception:
            pass
        try:
            r = db.one("SELECT CAST(encrypt_option AS NVARCHAR(10)) AS e FROM sys.dm_exec_connections WHERE session_id=@@SPID")
            if r is not None:
                enc = str(r["e"]).upper() == "TRUE"
                out.append(health._item("encrypt", G, "تشفير الاتصال بالسيرفر", OK if enc else WARN,
                                        "مشفّر ✔" if enc else "غير مشفّر — ثبّت تعريف ODBC 18 على الأجهزة (صفحة الشبكة)"))
        except Exception:
            pass
    out.append(health._item("disc", G, "اكتشاف السيرفر", OK, "موقّع بمفتاح القاعدة — لا يمكن انتحال السيرفر ✔"))
    if mobile_port:
        out.append(health._item("mobile", G, "منفذ خادم الجوال", INFO, "%s — الطلبات موقّعة (HMAC) ومحمية من التكرار" % mobile_port))
    return out
