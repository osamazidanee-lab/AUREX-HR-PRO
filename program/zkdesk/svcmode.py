# -*- coding: utf-8 -*-
"""100.20.0 — تشغيل البرنامج على السيرفر بدون تسجيل دخول ويندوز (وضع الخدمة).

مهمة في «مجدول مهام ويندوز» تشغّل البرنامج مخفياً (--service) بعد إقلاع الجهاز بـ30 ثانية — قبل أن يسجّل أحد دخوله —
بصلاحية مرتفعة وبحساب ويندوز نفسه (حتى تفتح كلمة سر القاعدة المحفوظة بحماية ويندوز DPAPI). كلمة سر حساب ويندوز
تُكتب مرة واحدة في نافذة ويندوز الرسمية ويحفظها ويندوز نفسه — البرنامج لا يراها ولا يحفظها أبداً.
لو توقف البرنامج لأي سبب، ويندوز يعيد تشغيله خلال دقيقة.
لما يفتح أحد البرنامج على السيرفر لاحقاً: يفتح كواجهة عادية والأعمال الآلية تبقى عند الخدمة (بلا تكرار)."""
import os
import socket
import sys
import tempfile

SVC_ARG = "--service"
TASK = "AUREX HR PRO Service"
MARK_PORT = 47432                   # علامة «الخدمة شغّالة» على 127.0.0.1 فقط


def is_service(argv=None):
    return SVC_ARG in (argv if argv is not None else sys.argv)


def hold_marker(port=MARK_PORT):
    """الخدمة تحجز العلامة. يرجع socket أو None لو نسخة خدمة أخرى شغّالة."""
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if os.name == "nt":
            s.setsockopt(socket.SOL_SOCKET, getattr(socket, "SO_EXCLUSIVEADDRUSE", 0xFFFFFFFB), 1)
        s.bind(("127.0.0.1", port)); s.listen(1)
        return s
    except OSError:
        return None


def service_running(port=MARK_PORT):
    try:
        socket.create_connection(("127.0.0.1", port), timeout=0.3).close()
        return True
    except OSError:
        return False


def exe_path():
    if getattr(sys, "frozen", False):
        return sys.executable, SVC_ARG
    main = os.path.abspath(sys.argv[0]) if sys.argv and sys.argv[0] else "run_desktop.py"
    return sys.executable, '"%s" %s' % (main, SVC_ARG)


def _ps(s):
    return str(s).replace("'", "''")


def install_script(status_file, exe=None, args=None):
    exe_, args_ = exe_path()
    exe, args = exe or exe_, args or args_
    return "\n".join([
        "$ErrorActionPreference = 'Stop'",
        "$st = '%s'" % _ps(status_file),
        "function S($t) { Add-Content -Path $st -Value $t -Encoding UTF8 }",
        "try {",
        "  S '10|نافذة ويندوز لكلمة سر الحساب'",
        "  $u = \"$env:USERDOMAIN\\$env:USERNAME\"",
        "  $c = Get-Credential -UserName $u -Message 'AUREX HR PRO: اكتب كلمة سر حساب ويندوز هذا ليعمل البرنامج بعد إقلاع السيرفر بدون تسجيل دخول. يحفظها ويندوز فقط.'",
        "  if (-not $c) { S 'FAIL|أُلغيت نافذة كلمة المرور'; exit }",
        "  $p = $c.GetNetworkCredential().Password",
        "  if (-not $p) { S 'FAIL|حساب ويندوز بلا كلمة سر، ضع كلمة سر للحساب أولاً'; exit }",
        "  S '50|إنشاء مهمة التشغيل التلقائي'",
        "  $a = New-ScheduledTaskAction -Execute '%s' -Argument '%s' -WorkingDirectory '%s'" % (_ps(exe), _ps(args), _ps(os.path.dirname(exe))),
        "  $t = New-ScheduledTaskTrigger -AtStartup; $t.Delay = 'PT30S'",
        "  $s = New-ScheduledTaskSettingsSet -AllowStartIfOnBatteries -DontStopIfGoingOnBatteries -StartWhenAvailable "
        "-ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 999 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew",
        "  Register-ScheduledTask -TaskName '%s' -Action $a -Trigger $t -Settings $s -User $c.UserName -Password $p -RunLevel Highest -Force | Out-Null" % TASK,
        "  $p = $null",
        "  S '90|تشغيل الخدمة الآن'",
        "  Start-ScheduledTask -TaskName '%s'" % TASK,
        "  S 'DONE|'",
        "} catch { S ('FAIL|' + $_.Exception.Message) }",
    ])


def remove_script(status_file):
    return "\n".join([
        "$st = '%s'" % _ps(status_file),
        "try { Stop-ScheduledTask -TaskName '%s' -ErrorAction SilentlyContinue; Unregister-ScheduledTask -TaskName '%s' -Confirm:$false -ErrorAction Stop;"
        " Add-Content $st 'DONE|' -Encoding UTF8 } catch { Add-Content $st ('FAIL|' + $_.Exception.Message) -Encoding UTF8 }" % (TASK, TASK),
    ])


def task_installed(runner=None):
    if sys.platform != "win32" and runner is None:
        return False
    import subprocess
    run_ = runner or (lambda a: subprocess.run(a, capture_output=True, text=True, timeout=10, creationflags=0x08000000).returncode)
    try:
        return run_(["schtasks", "/Query", "/TN", TASK]) == 0
    except Exception:
        return False


def run(script_text, name="aurex_svc"):
    """يكتب السكربت ويشغّله بصلاحية مدير (نافذة UAC). يرجع ملف الحالة."""
    from . import netsys
    d = tempfile.mkdtemp(prefix=name + "_")
    st = os.path.join(d, "status.txt")
    p = os.path.join(d, "run.ps1")
    open(p, "w", encoding="utf-8-sig").write(script_text.replace("__STATUS__", st))
    if not netsys.run_elevated(p):
        raise OSError("أُلغيت موافقة ويندوز")
    return st
