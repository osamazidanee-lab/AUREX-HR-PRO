# -*- coding: utf-8 -*-
"""فحص صحة النظام وإصلاحه (100.12.0) — منطق بلا واجهة، قابل للاختبار على SQLite وSQL Server.

يفحص: سرعة الاتصال بقاعدة البيانات، حجمها مقابل حد نسخة SQL Server Express (10 GB)، الفهارس المطلوبة للسرعة،
تجزئة الفهارس، الإحصائيات، تراكم السجلات، آخر نسخة احتياطية، أجهزة البصمة على الشبكة (اتصال TCP بالمنفذ)،
والأجهزة الفرعية المتصلة. كل نتيجة: {key, group, title, status(ok/warn/bad/info), detail, fix} — وfix مفتاح
إصلاح تلقائي يفهمه repair()."""
import os
import socket
import time
from datetime import datetime, timedelta

OK, WARN, BAD, INFO = "ok", "warn", "bad", "info"
EXPRESS_LIMIT_MB = 10240.0          # حد حجم قاعدة البيانات في SQL Server Express

# فهارس السرعة لكل الجداول الكبيرة (أي ناقص منها يُنشأ تلقائياً بالإصلاح)
INDEXES = (("ix_punch_ts", "punches", "ts"), ("ix_punch_code_ts", "punches", "code, ts"),
           ("ix_audit_ts", "audit", "ts"), ("ix_leaves_emp", "leaves", "emp_id"), ("ix_loans_emp", "loans", "emp_id"),
           ("ix_adj_month_emp", "adjustments", "month, emp_id"), ("ix_errands_emp_day", "errands", "emp_id, day"),
           ("ix_warn_emp", "hr_warnings", "emp_id"), ("ix_files_emp", "hr_files", "emp_id"),
           # 100.29.2 (فحص الأداء): خصم «الخروج بإذن» و«استراحات الجوال» (errands.private_map) كان يمسح جدول البصمات كله
           # (كل السنين) مع كل كشف حضور/راتب/تقرير — حتى لموظف واحد. فهرس يغطي الاستعلامين فيصيران بحثاً مباشراً.
           ("ix_punch_kind", "punches", "punch, source"),
           # 100.30.1 (5000 موظف): الخصم صار يُقرأ لأيام المدى المطلوب فقط (punch + نافذة ts)؛ فهرس يغطي الاستعلامين كلياً
           # (code وsource من الفهرس نفسه بلا قراءة الجدول) فيصير كشف الشهر بحثاً في نطاق صغير بدل ملايين البصمات.
           ("ix_punch_kind_ts", "punches", "punch, ts, source, code"),
           # 100.37.1: الجدول الذكي (roster_map) بيقرأ مدى أيام لكل الموظفين — المفتاح (emp_id, day) ما بيخدم البحث بالتاريخ
           ("ix_roster_day", "roster", "day"),
           # 100.38.0: اعتماد الإضافي بيقرأ مدى أيام الشهر مع كل كشف — بحث بالتاريخ والحالة
           ("ix_otreq_day", "ot_requests", "day, status"),
           # 100.41.0: صفحة «سجل التعديلات» بتفلتر بالموظف والتاريخ والنوع على 100 ألف سطر وأكثر
           ("ix_chg_emp", "change_log", "emp_id, id"), ("ix_chg_ts", "change_log", "ts"), ("ix_chg_ent", "change_log", "entity, id"),
           ("ix_chg_undo", "change_log", "undo_of"))

DEFAULTS = {"alert_latency_ms": 250, "alert_db_pct": 80, "alert_backup_days": 3, "alert_audit_rows": 500000,
            "alert_devices": 1, "alert_on_start": 1}


def thresholds(get):
    out = {}
    for k, d in DEFAULTS.items():
        try:
            out[k] = int(float(get(k, str(d)) or d))
        except ValueError:
            out[k] = d
    return out


def _item(key, group, title, status, detail, fix=""):
    return {"key": key, "group": group, "title": title, "status": status, "detail": detail, "fix": fix}


# ------------------------------------------------------------------ قاعدة البيانات
def latency_ms(db, n=5):
    """متوسط زمن استعلام بسيط ذهاباً وإياباً (ملّي ثانية)."""
    t = []
    for _ in range(n):
        a = time.perf_counter()
        db.one("SELECT 1 AS x")
        t.append((time.perf_counter() - a) * 1000.0)
    t.sort()
    return round(sum(t[: max(1, n - 1)]) / max(1, n - 1), 1)        # بلا أبطأ قراءة (تذبذب)


def server_info(db):
    """بيانات الخادم للعرض: المحرّك، الإصدار، النسخة (Express/Standard)، اسم القاعدة والخادم، الحجم."""
    out = {"engine": "SQLite (مدمجة)", "version": "", "edition": "", "server": "", "database": "", "size_mb": 0.0,
           "limit_mb": 0.0, "express": False, "connections": 0, "pool": 0}
    if db.kind == "mssql":
        out["engine"] = "Microsoft SQL Server"
        try:
            r = db.one("SELECT CAST(SERVERPROPERTY('ProductVersion') AS NVARCHAR(64)) AS v, CAST(SERVERPROPERTY('Edition') AS NVARCHAR(128)) AS e, "
                       "CAST(SERVERPROPERTY('ServerName') AS NVARCHAR(128)) AS s, DB_NAME() AS d")
            out.update(version=r["v"] or "", edition=r["e"] or "", server=r["s"] or "", database=r["d"] or "")
        except Exception:
            pass
        try:
            r = db.one("SELECT SUM(CAST(size AS BIGINT))*8/1024.0 AS mb FROM sys.database_files WHERE type=0")
            out["size_mb"] = float(r["mb"] or 0)
        except Exception:
            pass
        try:
            r = db.one("SELECT COUNT(*) AS c FROM sys.dm_exec_sessions WHERE database_id=DB_ID()")
            out["connections"] = int(r["c"] or 0)
        except Exception:
            pass
        out["express"] = "express" in out["edition"].lower()
        out["limit_mb"] = EXPRESS_LIMIT_MB if out["express"] else 0.0
        out["pool"] = getattr(getattr(db, "_pool", None), "size", 0)
    else:
        try:
            r = db.one("PRAGMA page_count"); n = list(r.values())[0] if r else 0
            r = db.one("PRAGMA page_size"); s = list(r.values())[0] if r else 0
            out["size_mb"] = n * s / 1048576.0
            r = db.one("SELECT sqlite_version() AS v"); out["version"] = r["v"] if r else ""
        except Exception:
            pass
    return out


def _count(db, table):
    try:
        r = db.one("SELECT COUNT(*) AS c FROM %s" % table)
        return int(r["c"] or 0) if r else 0
    except Exception:
        return -1


def table_sizes(db):
    return {t: _count(db, t) for t in ("employees", "punches", "audit", "leaves", "loans", "adjustments", "errands")}


def _has_table(db, t):
    return _count(db, t) >= 0


def missing_indexes(db):
    have = set()
    try:
        if db.kind == "mssql":
            have = {r["name"] for r in db.q("SELECT name FROM sys.indexes WHERE name IS NOT NULL")}
        else:
            have = {r["name"] for r in db.q("SELECT name FROM sqlite_master WHERE type='index'")}
    except Exception:
        return []
    return [(n, t, c) for n, t, c in INDEXES if n not in have and _has_table(db, t)]


def fragmented(db, pct=30.0, pages=1000):
    """فهارس SQL Server المجزّأة (تُبطئ القراءة مع الوقت)."""
    if db.kind != "mssql":
        return []
    try:
        return db.q("SELECT OBJECT_NAME(s.object_id) AS tbl, i.name AS idx, CAST(s.avg_fragmentation_in_percent AS FLOAT) AS pct "
                    "FROM sys.dm_db_index_physical_stats(DB_ID(), NULL, NULL, NULL, 'LIMITED') s JOIN sys.indexes i "
                    "ON i.object_id=s.object_id AND i.index_id=s.index_id WHERE i.name IS NOT NULL AND s.page_count>=? "
                    "AND s.avg_fragmentation_in_percent>=?", (pages, pct))
    except Exception:
        return []


def last_backup_age_days():
    try:
        from . import backup
        lst = backup.list_backups()
    except Exception:
        return None
    if not lst:
        return None
    try:
        newest = max(os.path.getmtime(x[3]) for x in lst)
    except (OSError, IndexError, TypeError):
        return None
    return (time.time() - newest) / 86400.0


# ------------------------------------------------------------------ الشبكة والأجهزة
def tcp_ms(host, port, timeout=1.5):
    """زمن فتح اتصال TCP (ملّي ثانية) أو None إذا لم يرد الجهاز."""
    a = time.perf_counter()
    try:
        s = socket.create_connection((host, int(port)), timeout=timeout)
        s.close()
        return round((time.perf_counter() - a) * 1000.0, 1)
    except (OSError, ValueError):
        return None


def check_devices(repo, probe=tcp_ms):
    """أجهزة البصمة المسجلة: هل ترد على منفذها؟ [{name, ip, port, ms}]"""
    out = []
    try:
        devs = repo.devices()
    except Exception:
        devs = []
    for d in devs:
        ip = (d.get("ip") or "").strip()
        if not ip:
            continue
        out.append({"name": d.get("name") or ip, "ip": ip, "port": d.get("port") or 4370, "ms": probe(ip, d.get("port") or 4370)})
    return out


# ------------------------------------------------------------------ الفحص الكامل
def sql_service_state(name="MSSQL$SQLEXPRESS", runner=None):
    """(start_type, running) لخدمة SQL Server المحلية عبر sc.exe — ويندوز فقط، وإلا (None, None)."""
    import subprocess, sys
    if sys.platform != "win32" and runner is None:
        return None, None
    run_ = runner or (lambda args: subprocess.run(args, capture_output=True, text=True, timeout=8,
                                                   creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0)).stdout)
    try:
        qc, q = run_(["sc", "qc", name]) or "", run_(["sc", "query", name]) or ""
    except Exception:
        return None, None
    st = "auto" if "AUTO_START" in qc else ("manual" if "DEMAND_START" in qc else ("disabled" if "DISABLED" in qc else None))
    return st, ("RUNNING" in q) if q else None


def os_item(build=None, name=None):
    """100.15.1: نظام التشغيل ودعمه (Windows Server 2016 / Windows 10 1607 فما فوق)."""
    import platform, sys
    if build is None:
        if sys.platform != "win32":
            return None
        try:
            build = int(sys.getwindowsversion().build)
        except Exception:
            return None
    name = name or ("Windows %s" % platform.release())
    if build < 14393:
        return _item("os", "البرنامج", "نظام التشغيل", BAD, "%s (بناء %d) — غير مدعوم: الحد الأدنى Windows 10 1607 أو Windows Server 2016" % (name, build))
    note = " · قاعدة السيرفر عليه: SQL Server 2022 Express" if build < 17763 else ""
    return _item("os", "البرنامج", "نظام التشغيل", OK, "%s (بناء %d) — مدعوم%s" % (name, build, note))


def server_bg_items(db, get, svc=sql_service_state, autostart=None, role=None):
    out = []
    it = os_item()
    if it:
        out.append(it)
    if getattr(db, "kind", "") == "mssql":
        st, running = svc()
        if st is not None:
            ok = st == "auto" and running
            out.append(_item("sql_service", "قاعدة البيانات", "خدمة SQL Server بالخلفية", OK if ok else BAD,
                             "تعمل دائماً بالخلفية وتبدأ تلقائياً مع ويندوز" if ok else
                             "نوع التشغيل: %s · %s — يجب أن تكون «تلقائي» وشغّالة (services.msc ← SQL Server (SQLEXPRESS))"
                             % ({"manual": "يدوي", "disabled": "معطّلة"}.get(st, st), "شغّالة" if running else "متوقفة")))
    try:                                                   # 100.15.2: إعداد الخلفية خاص بهذا الجهاز (لا المشترك)
        from .gui import bgmode
        bg_on = bgmode.wanted_value(get, role or bgmode.local_role())
    except Exception:
        bgmode, bg_on = None, False
    if bg_on:
        if autostart is None:
            try:
                autostart = bgmode.autostart_enabled() if bgmode.is_windows() else None
            except Exception:
                autostart = None
        if autostart is not None:
            out.append(_item("bg_mode", "البرنامج", "تشغيل السيرفر مع ويندوز", OK if autostart else WARN,
                             "مفعّل — يبدأ بالخلفية مع ويندوز ويبقى شغّالاً" if autostart else "غير مفعّل — فعّله من التفضيلات «يعمل بالخلفية دائماً»"))
    return out


def run(repo, get=None, probe=tcp_ms, ui_lag_ms=None):
    """يرجع قائمة نتائج مرتبة حسب المجموعة."""
    get = get or (lambda k, d="": repo.setting(k, d))
    th = thresholds(get)
    db = repo.db
    res = []
    # 1) الاتصال بقاعدة البيانات
    try:
        ms = latency_ms(db)
        st = OK if ms < th["alert_latency_ms"] * 0.4 else (WARN if ms < th["alert_latency_ms"] else BAD)
        res.append(_item("db_latency", "قاعدة البيانات", "سرعة الاتصال بقاعدة البيانات", st,
                         "%.1f ملّي ثانية لكل استعلام%s" % (ms, "" if st == OK else " — الشبكة بين هذا الجهاز والسيرفر بطيئة أو السيرفر مشغول")))
    except Exception as e:
        res.append(_item("db_latency", "قاعدة البيانات", "الاتصال بقاعدة البيانات", BAD, "فشل الاتصال: %s" % str(e)[:160]))
        return res
    info = server_info(db)
    if info["limit_mb"]:
        pct = 100.0 * info["size_mb"] / info["limit_mb"]
        st = OK if pct < th["alert_db_pct"] - 15 else (WARN if pct < th["alert_db_pct"] else BAD)
        res.append(_item("db_size", "قاعدة البيانات", "حجم قاعدة البيانات", st,
                         "%.0f MB من %.0f MB (%.0f%%) — حد نسخة %s%s" % (info["size_mb"], info["limit_mb"], pct, info["edition"] or "Express",
                                                                         "" if st == OK else ". أرشف البصمات القديمة أو رقِّ SQL Server لنسخة Standard"),
                         "archive" if st != OK else ""))
    else:
        res.append(_item("db_size", "قاعدة البيانات", "حجم قاعدة البيانات", OK, "%.1f MB — بلا حد حجم" % info["size_mb"]))
    sizes = table_sizes(db)
    res.append(_item("db_rows", "قاعدة البيانات", "حجم البيانات", INFO, "%s موظف · %s بصمة · %s سجل تدقيق"
                     % tuple("{:,}".format(max(0, sizes[k])) for k in ("employees", "punches", "audit"))))
    miss = missing_indexes(db)
    res.append(_item("db_indexes", "قاعدة البيانات", "فهارس السرعة", WARN if miss else OK,
                     ("ناقص %d فهرس: %s — يُنشأ تلقائياً بالإصلاح" % (len(miss), "، ".join(n for n, _, _ in miss))) if miss else "كل الفهارس موجودة (%d)" % len(INDEXES),
                     "indexes" if miss else ""))
    frag = fragmented(db)
    if db.kind == "mssql":
        res.append(_item("db_frag", "قاعدة البيانات", "تجزئة الفهارس", WARN if frag else OK,
                         ("%d فهرس مجزّأ (أعلاها %.0f%%) — إعادة ترتيب تلقائية بالإصلاح" % (len(frag), max(f["pct"] for f in frag))) if frag else "الفهارس مرتبة",
                         "defrag" if frag else ""))
    res.append(_item("db_stats", "قاعدة البيانات", "إحصائيات الاستعلامات", INFO, "تحديثها يسرّع التقارير الكبيرة", "stats"))
    if sizes.get("audit", 0) > th["alert_audit_rows"]:
        res.append(_item("audit_rows", "قاعدة البيانات", "سجل التدقيق كبير", WARN,
                         "{:,} سجل — يمكن أرشفة ما هو أقدم من سنتين".format(sizes["audit"]), "trim_audit"))
    for it in audit_chain_items(db):
        res.append(it)
    age = last_backup_age_days()
    if age is None:
        res.append(_item("backup", "قاعدة البيانات", "النسخ الاحتياطي", WARN, "لا توجد أي نسخة احتياطية بعد — خذ نسخة الآن", "backup"))
    else:
        st = OK if age < th["alert_backup_days"] else WARN
        res.append(_item("backup", "قاعدة البيانات", "النسخ الاحتياطي", st, "آخر نسخة قبل %s" % (
            "أقل من يوم" if age < 1 else "%d يوم" % int(age)), "backup" if st != OK else ""))
    # 1ب) 100.15.0: السيرفر يعمل بالخلفية دائماً — خدمة SQL Server تلقائية وشغّالة، والبرنامج يبدأ مع ويندوز
    for it in server_bg_items(db, get):
        res.append(it)
    # 2) الشبكة وأجهزة البصمة
    devs = check_devices(repo, probe)
    if not devs:
        res.append(_item("devices", "الشبكة والأجهزة", "أجهزة البصمة", INFO, "لا توجد أجهزة بصمة مسجلة"))
    for d in devs:
        if d["ms"] is None:
            res.append(_item("dev_%s" % d["ip"], "الشبكة والأجهزة", "جهاز البصمة: %s" % d["name"], BAD,
                             "لا يرد على %s:%s — تأكد أنه شغّال وموصول بنفس الشبكة وأن رقم IP صحيح" % (d["ip"], d["port"])))
        else:
            res.append(_item("dev_%s" % d["ip"], "الشبكة والأجهزة", "جهاز البصمة: %s" % d["name"], OK if d["ms"] < 150 else WARN,
                             "متصل · %s:%s · %.0f ms" % (d["ip"], d["port"], d["ms"])))
    try:
        from . import netsys
        cl = netsys.clients(db)
    except Exception:
        cl = []
    if cl:
        on = sum(1 for c in cl if c.get("online"))
        res.append(_item("clients", "الشبكة والأجهزة", "أجهزة البرنامج على الشبكة", INFO, "%d متصل الآن من %d" % (on, len(cl))))
    # 3) البرنامج
    if ui_lag_ms is not None:
        st = OK if ui_lag_ms < 80 else (WARN if ui_lag_ms < 400 else BAD)
        res.append(_item("ui_lag", "البرنامج", "سرعة استجابة الواجهة", st, "تأخير %.0f ملّي ثانية%s" % (ui_lag_ms, "" if st == OK else " — أغلق الصفحات الثقيلة أو أعد تشغيل البرنامج")))
    mem = process_memory_mb()
    if mem:
        st = OK if mem < 900 else WARN
        res.append(_item("memory", "البرنامج", "استهلاك الذاكرة", st, "%.0f MB" % mem, "cache" if st != OK else ""))
    # 100.51.0: المعالج + زمن الفتح + مسجّل العمليات البطيئة
    from . import perf
    cpu = perf.cpu_percent()
    if cpu is not None:
        st = OK if cpu < 35 else (WARN if cpu < 75 else BAD)
        res.append(_item("cpu", "البرنامج", "استهلاك المعالج", st, "%.0f%% من قدرة الجهاز%s" % (
            cpu, "" if st == OK else " — في عملية ثقيلة شغّالة الآن (سحب، تقرير كبير، صيانة)")))
    try:
        su = perf.startup_item(repo)
    except Exception:
        su = None
    if su:
        res.append(_item("startup", "البرنامج", "سرعة فتح البرنامج", su[0], su[1]))
    st, det = perf.health_item()
    res.append(_item("slow_ops", "البرنامج", "العمليات البطيئة", st, det))
    res.append(_item("cache", "البرنامج", "الذاكرة المؤقتة للبرنامج", INFO, "تفريغها يخفف البرنامج بعد الاستعمال الطويل", "cache"))
    return res


def process_memory_mb():
    try:
        import psutil
        return psutil.Process().memory_info().rss / 1048576.0
    except Exception:
        pass
    try:
        import resource
        return resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0
    except Exception:
        return 0.0


def problems(results):
    return [r for r in results if r["status"] in (WARN, BAD)]


def score(results):
    """نسبة صحة النظام 0..100."""
    rated = [r for r in results if r["status"] in (OK, WARN, BAD)]
    if not rated:
        return 100
    w = {OK: 1.0, WARN: 0.5, BAD: 0.0}
    return int(round(100 * sum(w[r["status"]] for r in rated) / len(rated)))


# ------------------------------------------------------------------ الإصلاح
def create_indexes(db):
    n = 0
    for name, t, cols in missing_indexes(db):
        try:
            db.x("CREATE INDEX %s ON %s(%s)" % (name, t, cols)); n += 1
        except Exception:
            pass
    return n


def update_stats(db):
    try:
        if db.kind == "mssql":
            db.x("EXEC sp_updatestats")
        else:
            db.x("ANALYZE")
        return True
    except Exception:
        return False


def defrag(db):
    n = 0
    for f in fragmented(db):
        try:
            op = "REBUILD" if f["pct"] >= 40 else "REORGANIZE"
            db.x("ALTER INDEX [%s] ON [%s] %s" % (f["idx"].replace("]", ""), f["tbl"].replace("]", ""), op)); n += 1
        except Exception:
            pass
    return n


def audit_chain_items(db, limit=5000):
    """100.30.1 (R4): فحص سلسلة سجل التدقيق المفتاحية لآخر `limit` سطر — أي تعديل/حذف/إضافة بالقاعدة مباشرة يظهر هنا."""
    try:
        from . import auditchain
        r = auditchain.verify(db, limit=limit)
    except Exception as e:
        return [_item("audit_chain", "قاعدة البيانات", "سلامة سجل التدقيق", WARN, "تعذّر الفحص: %s" % str(e)[:120])]
    if not r.get("keyed") or not (r["checked"] or r["unsigned"] or r["broken"]):
        return []
    if r["broken"]:
        return [_item("audit_chain", "قاعدة البيانات", "سلامة سجل التدقيق", BAD,
                      "السلسلة مكسورة في %d سطر (أولها رقم %s: %s) — عُدّل أو حُذف سجل تدقيق مباشرة بالقاعدة خارج البرنامج"
                      % (len(r["broken"]), r["broken"][0][0], r["broken"][0][1]))]
    if r["unsigned"]:
        return [_item("audit_chain", "قاعدة البيانات", "سلامة سجل التدقيق", WARN,
                      "%d سطر غير موقّع بعد بدء التوقيع — من أجهزة بنسخة أقدم (حدّثها) أو أُدخل مباشرة بالقاعدة" % r["unsigned"])]
    return [_item("audit_chain", "قاعدة البيانات", "سلامة سجل التدقيق", OK, "%d سطر موقّع وسليم" % r["checked"])]


def trim_audit(db, years=2):
    cut = (datetime.now() - timedelta(days=365 * years)).strftime("%Y-%m-%d %H:%M:%S")
    try:
        from . import auditchain                    # 100.30.1: مرساة موقّعة حتى لا يُعدّ أول سطر باقٍ كسراً بالسلسلة
        auditchain.record_trim(db, cut)
        return db.x("DELETE FROM audit WHERE ts<?", (cut,)) or 0
    except Exception:
        return 0


ARCH_COLS = "id,device_id,code,ts,status,punch,source"


def archive_punches(db, before, dest_db=None):
    """أرشفة البصمات الأقدم من تاريخ: تُنسخ لجدول punches_archive ثم تُحذف من الجدول الأساسي (التقارير القديمة تبقى
    ممكنة من الأرشيف). يرجع عدد البصمات المؤرشفة.
    100.15.2: على SQL Server كان SELECT * INTO ينسخ خاصية IDENTITY فيفشل الإدراج (خطأ 8101) — الجدول يُنشأ الآن
    بعمود id عادي، والنسخ+الحذف معاملة واحدة ذرّية على المحرّكين (لا نسخ بلا حذف ولا حذف بلا نسخ)."""
    cut = "%s 00:00:00" % before
    with db.admin() as raw:                                     # 100.37.1: اتصال متجدّد ومهلة أطول
        cur = raw.cursor()
        try:
            ident = False
            if db.kind == "mssql":
                cur.execute("IF OBJECT_ID('punches_archive') IS NULL CREATE TABLE punches_archive(id INT NOT NULL, "
                            "device_id INT NOT NULL DEFAULT 0, code NVARCHAR(30) NOT NULL, ts NVARCHAR(19) NOT NULL, "
                            "status INT NOT NULL DEFAULT 0, punch INT NOT NULL DEFAULT 0, source NVARCHAR(30) NOT NULL DEFAULT 'sync')")
                cur.execute("SELECT COLUMNPROPERTY(OBJECT_ID('punches_archive'), 'id', 'IsIdentity')")
                row = cur.fetchone()
                ident = bool(row and row[0] == 1)          # أرشيف قديم أُنشئ بـ SELECT * INTO (بخاصية IDENTITY)
                if ident:
                    cur.execute("SET IDENTITY_INSERT punches_archive ON")
            else:
                cur.execute("CREATE TABLE IF NOT EXISTS punches_archive AS SELECT %s FROM punches WHERE 0" % ARCH_COLS)
            # 100.39.1: فهرس للتحقق السريع وقت السحب (add_punches) ومنع النسخ المكرر للأرشيف
            # 100.51.0: + فهرسين لقراءة كشوف الأشهر المؤرشفة مباشرة (Repo.punch_src) بنفس سرعة الجدول الأساسي
            for ix, cols in (("ix_parch_dev_ts", "device_id, ts"), ("ix_parch_ts", "ts"), ("ix_parch_code_ts", "code, ts")):
                if db.kind == "mssql":
                    cur.execute("IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name='%s') CREATE INDEX %s ON punches_archive(%s)" % (ix, ix, cols))
                else:
                    cur.execute("CREATE INDEX IF NOT EXISTS %s ON punches_archive(%s)" % (ix, cols))
            cur.execute("INSERT INTO punches_archive(%s) SELECT %s FROM punches WHERE ts<?" % (ARCH_COLS, ARCH_COLS), (cut,))
            if ident:
                cur.execute("SET IDENTITY_INSERT punches_archive OFF")
            cur.execute("DELETE FROM punches WHERE ts<?", (cut,))
            n = cur.rowcount
            # 100.39.1: حد الأرشفة — جهاز البصمة بيرجّع كل سجله مع كل سحب، فالبصمات المؤرشفة كانت ترجع للجدول الأساسي
            # ومع الأرشفة الجاية تنسخ للأرشيف مرة تانية (تكرار). add_punches بيتجاهل بصمات السحب الأقدم من هالحد.
            cur.execute("SELECT v FROM meta WHERE k=?", ("cfg_archive_cut",))
            old = cur.fetchone()
            if not old:
                cur.execute("INSERT INTO meta(k,v) VALUES(?,?)", ("cfg_archive_cut", cut))
            elif str(old[0] or "") < cut:
                cur.execute("UPDATE meta SET v=? WHERE k=?", (cut, "cfg_archive_cut"))
            raw.commit()
        except Exception:
            raw.rollback()
            if ident:
                try:
                    cur.execute("SET IDENTITY_INSERT punches_archive OFF")
                except Exception:
                    pass
            raise
    return max(0, n or 0)


AUTO_ARCHIVE_MONTHS = 24          # 100.51.0: الافتراضي — البصمات الأقدم من سنتين بتنتقل للأرشيف تلقائياً (0 = متوقف)
MIN_ARCHIVE_MONTHS = 13           # أقل حد مسموح: ما منلمس السنة الحالية ولا الشهر اللي قبلها (رواتب مفتوحة، تصحيحات)


def archive_months(get):
    try:
        v = int(float(get("auto_archive_months", str(AUTO_ARCHIVE_MONTHS)) or AUTO_ARCHIVE_MONTHS))
    except ValueError:
        v = AUTO_ARCHIVE_MONTHS
    return 0 if v <= 0 else max(MIN_ARCHIVE_MONTHS, v)


def archive_cut_for(today, months):
    """أول يوم بالشهر اللي قبل months شهر — أرشفة بأشهر كاملة (ما في كشف شهر بينقسم نصّين)."""
    y, m = today.year, today.month - months
    while m <= 0:
        m += 12; y -= 1
    return "%04d-%02d-01" % (y, m)


def auto_archive(repo, now=None):
    """100.51.0: الأرشفة التلقائية — مرة بالشهر من الصيانة الليلية. البصمات ما بتنحذف: بتنتقل لجدول الأرشيف،
    والكشوف والتقارير القديمة بتقرأها من هناك تلقائياً. يرجع (عدد المؤرشف، حد الأرشفة) أو None لو مش وقتها."""
    now = now or datetime.now()
    get = lambda k, d="": repo.setting(k, d)
    months = archive_months(get)
    if not months:
        return None
    stamp = now.strftime("%Y-%m")
    if (get("archive_auto_last", "") or "") == stamp:
        return None
    cut = archive_cut_for(now.date(), months)
    old = (repo.db.one("SELECT COUNT(*) AS n FROM punches WHERE ts<?", (cut + " 00:00:00",)) or {}).get("n") or 0
    n = archive_punches(repo.db, cut) if old else 0
    repo.set_setting("archive_auto_last", stamp)
    repo.__dict__.pop("_cfg", None)                  # حد الأرشفة الجديد يبان فوراً للسحب والكشوف
    return n, cut


def repair(repo, keys, backup_fn=None):
    """ينفّذ الإصلاحات المطلوبة ويرجع [(عنوان، نتيجة)]."""
    db, out = repo.db, []
    keys = list(dict.fromkeys(k for k in keys if k))
    if "indexes" in keys:
        out.append(("إنشاء الفهارس الناقصة", "أُنشئ %d فهرس" % create_indexes(db)))
    if "defrag" in keys:
        out.append(("إعادة ترتيب الفهارس", "رُتّب %d فهرس" % defrag(db)))
    if "stats" in keys:
        out.append(("تحديث الإحصائيات", "تم" if update_stats(db) else "تعذّر"))
    if "trim_audit" in keys:
        out.append(("أرشفة سجل التدقيق القديم", "حُذف %d سجل أقدم من سنتين" % trim_audit(db)))
    if "cache" in keys:
        import gc
        gc.collect()
        out.append(("تفريغ الذاكرة المؤقتة", "تم"))
    if "backup" in keys and backup_fn:
        try:
            backup_fn(); out.append(("نسخة احتياطية", "تمت"))
        except Exception as e:
            out.append(("نسخة احتياطية", "تعذّرت: %s" % str(e)[:100]))
    return out


def quick_alerts(repo, probe=tcp_ms):
    """فحص خفيف دوري (كل نصف ساعة): يرجع قائمة تنبيهات نصية فقط بالمشاكل."""
    get = lambda k, d="": repo.setting(k, d)
    th = thresholds(get)
    out = []
    try:
        ms = latency_ms(repo.db, 3)
        if ms >= th["alert_latency_ms"]:
            out.append("قاعدة البيانات بطيئة (%.0f ms)" % ms)
    except Exception:
        return ["انقطع الاتصال بقاعدة البيانات"]
    info = server_info(repo.db)
    if info["limit_mb"] and 100.0 * info["size_mb"] / info["limit_mb"] >= th["alert_db_pct"]:
        out.append("قاعدة البيانات اقتربت من حدها (%.0f%%)" % (100.0 * info["size_mb"] / info["limit_mb"]))
    if missing_indexes(repo.db):
        out.append("فهارس سرعة ناقصة")
    age = last_backup_age_days()
    if age is None or age >= th["alert_backup_days"]:
        out.append("لا توجد نسخة احتياطية حديثة")
    if th["alert_devices"]:
        down = [d["name"] for d in check_devices(repo, probe) if d["ms"] is None]
        if down:
            out.append("أجهزة بصمة لا ترد: %s" % "، ".join(down[:3]))
    return out


def telegram_alert(repo, alerts, now=None, opener=None):
    """يرسل تنبيهات الفحص الدوري لتيليجرام المدير (إن كان مضبوطاً) — نفس التنبيهات لا تتكرر قبل 6 ساعات."""
    if not alerts or (repo.setting("alert_telegram", "1") or "1") != "1":
        return False
    from . import tgreport
    c = tgreport.conf(repo)
    if not (c["token"] and c["chat"]):
        return False
    now = now or datetime.now()
    sig = "|".join(sorted(alerts))
    last = repo.setting("health_tg_last", "") or ""
    try:
        lsig, lts = last.rsplit("@", 1)
        if lsig == sig and (now - datetime.strptime(lts, "%Y-%m-%d %H:%M")).total_seconds() < 6 * 3600:
            return False
    except ValueError:
        pass
    text = "⚠️ <b>تنبيه فحص النظام — AUREX HR PRO</b>\n" + "\n".join("• %s" % tgreport.esc(a) for a in alerts) + "\n\nافتح «فحص النظام» واضغط «إصلاح كل المشاكل»."
    tgreport.send(c["token"], c["chat"], text, opener)
    repo.set_setting("health_tg_last", "%s@%s" % (sig, now.strftime("%Y-%m-%d %H:%M")))
    return True


def security_alert(repo, incidents, opener=None):
    """تنبيه أمني فوري لتيليجرام المدير (بلا تأجيل): محاولات اختراق أو تلاعب سُجّلت على هذا الجهاز."""
    if not incidents:
        return False
    from . import netsys, tgreport
    c = tgreport.conf(repo)
    if not (c["token"] and c["chat"]):
        return False
    text = ("🚨 <b>تنبيه أمني — AUREX HR PRO</b>\nالجهاز: %s\n" % netsys.hostname()) + "\n".join("• %s" % x for x in incidents[:15])
    tgreport.send(c["token"], c["chat"], text, opener)
    return True
