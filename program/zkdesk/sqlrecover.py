# -*- coding: utf-8 -*-
"""100.20.0 — صيانة SQL Server عند تشغيل السيرفر قبل فتح البرنامج.

بعد إطفاء مفاجئ أو انقطاع كهرباء قد لا تقوم القاعدة: خدمة SQL متوقفة، أو القاعدة «قيد الاسترداد» أو «بانتظار
الاسترداد/مشبوهة» أو تُركت على وضع مستخدم واحد. على السيرفر الرئيسي، لو فشل فتح القاعدة:
  1) يشغّل خدمة SQL Server لو متوقفة وينتظر حتى ترد (حتى 3 دقائق — الإقلاع بعد انقطاع يأخذ وقتاً).
  2) يفحص حالة القاعدة (بحساب مدير ويندوز) ويعالجها: ينتظر الاسترداد الطبيعي، يرجّع وضع تعدد المستخدمين،
     يعيد القاعدة للعمل، وعند التلف: إصلاح REPAIR_REBUILD الآمن فقط (لا يحذف أي بيانات أبداً).
  3) ثم يكمل البرنامج عادي. لو احتاجت القاعدة إصلاحاً يحذف بيانات — لا يفعله، ويبلّغ (الحل: آخر نسخة احتياطية)."""
import subprocess
import sys
import time

from . import netsys

OK_STATES = ("ONLINE",)


def service_name(runner=None):
    """اسم خدمة SQL Server المحلية (MSSQL$SQLEXPRESS عادة)."""
    if sys.platform != "win32" and runner is None:
        return "MSSQL$" + netsys.INSTANCE
    run_ = runner or (lambda a: subprocess.run(a, capture_output=True, text=True, timeout=10, creationflags=0x08000000).stdout)
    try:
        out = run_(["sc", "query", "type=", "service", "state=", "all"]) or ""
        for line in out.splitlines():
            line = line.strip()
            if line.upper().startswith("SERVICE_NAME:") and "MSSQL$" in line.upper():
                return line.split(":", 1)[1].strip()
    except Exception:
        pass
    return "MSSQL$" + netsys.INSTANCE


def start_service(name, runner=None):
    run_ = runner or (lambda a: subprocess.run(a, capture_output=True, text=True, timeout=60, creationflags=0x08000000 if sys.platform == "win32" else 0).returncode)
    try:
        run_(["sc", "config", name, "start=", "auto"])
        return run_(["sc", "start", name]) in (0, 1056)            # 1056 = تعمل أصلاً
    except Exception:
        return False


def wait_port(host, port, seconds=180, probe=None, progress=None, sleep=time.sleep):
    probe = probe or (lambda h, p: netsys.test_tcp(h, p, 2))
    end = time.time() + seconds
    while True:
        if probe(host, port):
            return True
        if time.time() >= end:
            return False
        if progress:
            progress("بانتظار تشغيل SQL Server…")
        sleep(3)


def heal(q, x, database, progress=None, sleep=time.sleep, wait_recovery=300):
    """q(sql)->rows، x(sql) على master بحساب مدير. يرجع (ok, [سجل])."""
    log = []

    def state():
        r = q("SELECT state_desc, user_access_desc FROM sys.databases WHERE name=N'%s'" % database.replace("'", "''"))
        return (r[0]["state_desc"], r[0]["user_access_desc"]) if r else (None, None)

    st, ua = state()
    if st is None:
        return False, ["القاعدة %s غير موجودة على هذا السيرفر" % database]
    end = time.time() + wait_recovery
    while st in ("RECOVERING", "RESTORING") and time.time() < end:
        if progress:
            progress("SQL Server يسترجع القاعدة بعد الإطفاء المفاجئ…")
        sleep(5); st, ua = state()
    db = "[%s]" % database.replace("]", "]]")
    if st in ("RECOVERY_PENDING", "SUSPECT", "OFFLINE", "EMERGENCY"):
        log.append("حالة القاعدة: %s" % st)
        if progress:
            progress("صيانة قاعدة البيانات…")
        try:
            x("ALTER DATABASE %s SET ONLINE" % db); log.append("أُعيدت القاعدة للعمل")
        except Exception as e:
            log.append("الإرجاع المباشر لم ينجح: %s" % str(e)[:120])
            try:
                x("ALTER DATABASE %s SET EMERGENCY" % db)
                x("ALTER DATABASE %s SET SINGLE_USER WITH ROLLBACK IMMEDIATE" % db)
                try:
                    x("DBCC CHECKDB(N'%s', REPAIR_REBUILD) WITH NO_INFOMSGS" % database.replace("'", "''"))
                    log.append("إصلاح آمن REPAIR_REBUILD (بلا فقدان بيانات)")
                finally:
                    x("ALTER DATABASE %s SET MULTI_USER" % db)
                x("ALTER DATABASE %s SET ONLINE" % db)
            except Exception as e2:
                log.append("تعذّر الإصلاح الآمن: %s" % str(e2)[:160])
        st, ua = state()
    if st == "ONLINE" and ua and ua != "MULTI_USER":
        try:
            x("ALTER DATABASE %s SET MULTI_USER WITH ROLLBACK IMMEDIATE" % db); log.append("أُرجع وضع تعدد المستخدمين")
        except Exception as e:
            log.append("تعذّر إرجاع تعدد المستخدمين: %s" % str(e)[:100])
        st, ua = state()
    ok = st in OK_STATES and (ua in (None, "MULTI_USER"))
    if not ok:
        log.append("القاعدة ما زالت %s — تحتاج استرجاع آخر نسخة احتياطية سليمة (لم يُحذف أي شيء)" % st)
    return ok, log


def _master_runner(server):
    import pyodbc
    from .sqlsrv import conn_string
    c = pyodbc.connect(conn_string(server, "master", trusted=True), autocommit=True, timeout=15)
    c.timeout = 0

    def q(sql):
        cur = c.cursor(); cur.execute(sql)
        cols = [d[0] for d in cur.description] if cur.description else []
        return [dict(zip(cols, r)) for r in cur.fetchall()] if cols else []

    def x(sql):
        cur = c.cursor(); cur.execute(sql)
        while cur.nextset():
            pass
    return c, q, x


def boot_recover(conn_file, progress=None, probe=None, starter=None, runner=None, sleep=time.sleep, port_wait=180):
    """على السيرفر الرئيسي فقط. يرجع (ok, [سجل]) — ok=True يعني جرّب فتح القاعدة من جديد."""
    cfg = netsys.read_conf(conn_file)
    if cfg.get("kind") == "sqlite" or netsys.role(conn_file) != "main":
        return False, []
    log = []
    host, port = netsys._hostport(netsys.normalize_server(cfg.get("server", "")))
    if host in ("", ".", "(local)", "localhost") or "\\" in str(cfg.get("server", "")):
        host = "127.0.0.1"
    port = port or int(cfg.get("sql_port") or netsys.SQL_PORT)
    probe = probe or (lambda h, p: netsys.test_tcp(h, p, 2))
    if not probe(host, port):
        name = service_name()
        if progress:
            progress("تشغيل خدمة SQL Server…")
        started = (starter or start_service)(name)
        log.append("تشغيل خدمة %s: %s" % (name, "تم" if started else "تعذّر (يحتاج صلاحية مدير)"))
        if not wait_port(host, port, port_wait, probe, progress, sleep):
            log.append("SQL Server لم يرد خلال %d ثانية" % port_wait)
            return False, log
    try:
        c, q, x = (runner or _master_runner)(cfg.get("server") or ".\\" + netsys.INSTANCE)
    except Exception as e:
        log.append("فحص الحالة بحساب المدير غير متاح: %s" % str(e)[:120])
        return True, log                                        # الخدمة تعمل: جرّب الفتح العادي
    try:
        ok, l2 = heal(q, x, cfg.get("database", ""), progress, sleep)
        return ok, log + l2
    finally:
        try:
            c.close()
        except Exception:
            pass
