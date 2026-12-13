# -*- coding: utf-8 -*-
"""100.18.0 — فحص قاعدة SQL Server من كل المشاكل وإصلاحها بدون حذف أي بيانات.

الفحص (قراءة فقط، لا يغيّر شيئاً):
  سلامة ملفات القاعدة (DBCC CHECKDB) · الصفحات التالفة · حالة القاعدة (ONLINE/SUSPECT) · إعدادات الحماية من
  انقطاع الكهرباء (CHECKSUM، زمن الاسترداد) · إعدادات السرعة مع عدد مستخدمين كبير (قراءة بلا انتظار RCSI،
  إحصائيات غير متزامنة، AUTO_CLOSE/AUTO_SHRINK) · ملف السجل (LOG) · المساحة الحرة على قرص السيرفر · الحجم
  مقابل حد Express · الفهارس الناقصة والمجزّأة · الإحصائيات القديمة · الأقفال العالقة الآن · خدمة SQL تبدأ مع ويندوز.

الإصلاح (لا يحذف أي سجل أبداً): تفعيل إعدادات الحماية والسرعة، إنشاء الفهارس، إعادة ترتيبها، تحديث
الإحصائيات، تصغير ملف السجل المتضخّم، وعند وجود تلف: DBCC CHECKDB REPAIR_REBUILD (وضع الإصلاح الوحيد
الذي يضمن عدم فقدان بيانات) بعد نسخة احتياطية — أي تلف أعمق يُطلب له استرجاع نسخة احتياطية بدل حذف بيانات."""
import time

from . import health

OK, WARN, BAD, INFO = health.OK, health.WARN, health.BAD, health.INFO
G_SAFE, G_SPEED, G_SPACE, G_IDX = "سلامة البيانات", "الحماية من انقطاع الكهرباء والسرعة", "المساحة والسجل", "الفهارس والإحصائيات"


def _it(key, group, title, status, detail, fix=""):
    return health._item(key, group, title, status, detail, fix)


# ------------------------------------------------------------------ اتصال إداري بلا مهلة (للعمليات الطويلة)
def admin_exec(db, sql, fetch=False, timeout=0):
    """تنفيذ على اتصال مستقل autocommit (ALTER DATABASE / DBCC لا تعمل داخل معاملة، وCHECKDB قد يطول)."""
    if db.kind != "mssql":
        cur = db.raw.cursor(); cur.execute(sql)
        rows = cur.fetchall() if fetch and cur.description else []
        db.raw.commit()
        return rows
    import pyodbc
    c = pyodbc.connect(db._pool.connstr if db._pool else db.connstr, autocommit=True, timeout=15)
    try:
        c.timeout = timeout
        cur = c.cursor(); cur.execute(sql)
        rows = []
        if fetch:
            while True:
                if cur.description:
                    rows += cur.fetchall()
                if not cur.nextset():
                    break
        else:
            while cur.nextset():
                pass
        return rows
    finally:
        c.close()


def _one(db, sql, params=()):
    try:
        return db.one(sql, params)
    except Exception:
        return None


# ------------------------------------------------------------------ الفحص
def db_options(db):
    return _one(db, "SELECT name, state_desc, user_access_desc, recovery_model_desc, page_verify_option_desc, "
                    "CAST(is_auto_close_on AS INT) AS ac, CAST(is_auto_shrink_on AS INT) AS ash, "
                    "CAST(is_read_committed_snapshot_on AS INT) AS rcsi, CAST(snapshot_isolation_state AS INT) AS si, "
                    "CAST(is_auto_update_stats_async_on AS INT) AS asy, CAST(target_recovery_time_in_seconds AS INT) AS trt, "
                    "log_reuse_wait_desc AS lrw FROM sys.databases WHERE database_id=DB_ID()")


def checkdb(db, deep=False, runner=None):
    """(سليمة؟، رسالة). PHYSICAL_ONLY سريع؛ deep = الفحص الكامل المنطقي أيضاً."""
    if db.kind != "mssql":
        try:
            r = db.one("PRAGMA integrity_check")
            v = str(list(dict(r).values())[0]) if r else "ok"
            return v == "ok", v
        except Exception as e:
            return False, str(e)[:300]
    sql = "DBCC CHECKDB WITH NO_INFOMSGS, ALL_ERRORMSGS" + ("" if deep else ", PHYSICAL_ONLY")
    try:
        (runner or (lambda s: admin_exec(db, s)))(sql)
        return True, ""
    except Exception as e:
        msg = str(e)
        if "permission" in msg.lower() or "(262)" in msg or "2571" in msg:
            return None, "لا توجد صلاحية لفحص الملفات (يحتاج حساب مالك القاعدة)"
        return False, msg[:400]


def check(db, deep=False, checkdb_fn=None, service_fn=None):
    """قائمة نتائج الفحص (نفس شكل health.run)."""
    out = []
    t0 = time.perf_counter()
    if db.kind != "mssql":
        ok, msg = (checkdb_fn or checkdb)(db, deep)
        out.append(_it("checkdb", G_SAFE, "سلامة ملف القاعدة", OK if ok else BAD, "سليمة" if ok else msg, "" if ok else "repair"))
        return out
    o = db_options(db) or {}
    # --- سلامة البيانات
    st = o.get("state_desc") or "?"
    out.append(_it("state", G_SAFE, "حالة القاعدة", OK if st == "ONLINE" else BAD,
                   "تعمل طبيعياً (ONLINE)" if st == "ONLINE" else "الحالة: %s — تحتاج تدخّل/استرجاع نسخة" % st))
    ua = o.get("user_access_desc") or "MULTI_USER"
    if ua != "MULTI_USER":
        out.append(_it("access", G_SAFE, "وضع الاستخدام", BAD, "القاعدة على وضع %s — الأجهزة الأخرى لا تستطيع الدخول" % ua, "multi"))
    ok, msg = (checkdb_fn or checkdb)(db, deep)
    if ok is None:
        out.append(_it("checkdb", G_SAFE, "سلامة ملفات القاعدة (CHECKDB)", INFO, msg))
    else:
        out.append(_it("checkdb", G_SAFE, "سلامة ملفات القاعدة (CHECKDB)", OK if ok else BAD,
                       ("لا يوجد أي تلف — فحص %s" % ("كامل" if deep else "سريع")) if ok else "يوجد تلف: " + msg, "" if ok else "repair"))
    sp = _one(db, "SELECT COUNT(*) AS n FROM msdb.dbo.suspect_pages WHERE database_id=DB_ID()")
    if sp is not None:
        n = int(sp["n"] or 0)
        out.append(_it("suspect", G_SAFE, "صفحات تالفة مسجّلة", OK if not n else BAD, "لا يوجد" if not n else "%d صفحة تالفة سجّلها SQL Server" % n, "" if not n else "repair"))
    # --- الحماية من انقطاع الكهرباء + السرعة
    pv = o.get("page_verify_option_desc") or ""
    out.append(_it("checksum", G_SPEED, "كشف التلف بعد انقطاع الكهرباء (CHECKSUM)", OK if pv == "CHECKSUM" else WARN,
                   "مفعّل" if pv == "CHECKSUM" else "غير مفعّل (%s)" % (pv or "?"), "" if pv == "CHECKSUM" else "options"))
    trt = int(o.get("trt") or 0)
    out.append(_it("recovery_time", G_SPEED, "سرعة الرجوع بعد إطفاء السيرفر فجأة", OK if 0 < trt <= 60 else WARN,
                   "استرداد خلال %d ثانية تقريباً" % trt if 0 < trt <= 60 else "غير مضبوط — قد يطول تشغيل القاعدة بعد انقطاع الكهرباء", "" if 0 < trt <= 60 else "options"))
    rc = int(o.get("rcsi") or 0)
    out.append(_it("rcsi", G_SPEED, "قراءة بلا انتظار مع مستخدمين كثيرين", OK if rc else WARN,
                   "مفعّلة — الشاشات لا تنتظر بعضها" if rc else "غير مفعّلة — مع مستخدمين كثيرين تنتظر الشاشات بعضها (بطء)", "" if rc else "options"))
    if int(o.get("ac") or 0):
        out.append(_it("autoclose", G_SPEED, "الإغلاق التلقائي للقاعدة", BAD, "مفعّل — يسبب بطء كبير مع كل اتصال", "options"))
    if int(o.get("ash") or 0):
        out.append(_it("autoshrink", G_SPEED, "التصغير التلقائي", WARN, "مفعّل — يسبب تجزئة وبطء", "options"))
    asy = int(o.get("asy") or 0)
    out.append(_it("stats_async", G_SPEED, "تحديث الإحصائيات بالخلفية", OK if asy else WARN,
                   "مفعّل" if asy else "غير مفعّل — بعض الاستعلامات تنتظر تحديث الإحصائيات", "" if asy else "options"))
    if service_fn:
        stt, run_ = service_fn()
        if stt is not None:
            out.append(_it("service", G_SPEED, "خدمة SQL Server تعمل مع تشغيل ويندوز", OK if stt == "auto" else BAD,
                           "تلقائي ✔ (ترجع تشتغل بعد انقطاع الكهرباء)" if stt == "auto" else "لا تبدأ تلقائياً — بعد انقطاع الكهرباء تبقى القاعدة متوقفة", "" if stt == "auto" else "service"))
    blk = _one(db, "SELECT COUNT(*) AS n FROM sys.dm_exec_requests WHERE blocking_session_id<>0")
    if blk is not None:
        n = int(blk["n"] or 0)
        out.append(_it("blocking", G_SPEED, "عمليات عالقة تنتظر بعضها الآن", OK if not n else WARN, "لا يوجد" if not n else "%d عملية تنتظر" % n))
    # --- المساحة والسجل
    info = health.server_info(db)
    size, lim = float(info.get("size_mb") or 0), float(info.get("limit_mb") or 0)
    if lim:
        pct = 100.0 * size / lim
        out.append(_it("size", G_SPACE, "حجم القاعدة مقابل حد Express", OK if pct < 80 else (WARN if pct < 95 else BAD),
                       "%.0f MB من %.0f MB (%.0f%%)" % (size, lim, pct), "" if pct < 80 else "archive"))
    else:
        out.append(_it("size", G_SPACE, "حجم القاعدة", INFO, "%.0f MB" % size))
    lg = _one(db, "SELECT CAST(total_log_size_in_bytes/1048576.0 AS FLOAT) AS mb, CAST(used_log_space_in_percent AS FLOAT) AS pct FROM sys.dm_db_log_space_usage")
    lrw = o.get("lrw") or ""
    if lg:
        big = float(lg["mb"] or 0) > max(1024.0, size * 1.5)
        stuck = lrw == "LOG_BACKUP"
        out.append(_it("log", G_SPACE, "ملف السجل (LOG)", WARN if (big or stuck) else OK,
                       "%.0f MB، مستخدم %.0f%%%s" % (float(lg["mb"] or 0), float(lg["pct"] or 0), " — يتضخّم بلا فائدة" if (big or stuck) else ""),
                       "log" if (big or stuck) else ""))
    dk = _one(db, "SELECT TOP 1 CAST(vs.available_bytes/1073741824.0 AS FLOAT) AS free_gb, CAST(vs.total_bytes/1073741824.0 AS FLOAT) AS total_gb, vs.volume_mount_point AS drv "
                  "FROM sys.database_files f CROSS APPLY sys.dm_os_volume_stats(DB_ID(), f.file_id) vs ORDER BY vs.available_bytes")
    if dk:
        fg = float(dk["free_gb"] or 0)
        out.append(_it("disk", G_SPACE, "المساحة الحرة على قرص السيرفر", OK if fg >= 10 else (WARN if fg >= 3 else BAD),
                       "%s متبقي %.1f GB من %.0f GB" % (dk.get("drv") or "", fg, float(dk["total_gb"] or 0))))
    # --- الفهارس والإحصائيات
    mi = health.missing_indexes(db)
    out.append(_it("indexes", G_IDX, "فهارس السرعة", OK if not mi else WARN, "كاملة" if not mi else "ناقص %d فهرس" % len(mi), "" if not mi else "indexes"))
    fr = health.fragmented(db)
    out.append(_it("defrag", G_IDX, "ترتيب الفهارس", OK if not fr else WARN, "مرتّبة" if not fr else "%d فهرس مجزّأ" % len(fr), "" if not fr else "defrag"))
    stale = _one(db, "SELECT COUNT(*) AS n FROM sys.stats s CROSS APPLY sys.dm_db_stats_properties(s.object_id, s.stats_id) p "
                     "WHERE OBJECTPROPERTY(s.object_id,'IsUserTable')=1 AND p.modification_counter > 1000 AND p.modification_counter > p.rows * 0.2")
    if stale is not None:
        n = int(stale["n"] or 0)
        out.append(_it("stats", G_IDX, "إحصائيات الاستعلامات", OK if not n else WARN, "حديثة" if not n else "%d إحصائية قديمة" % n, "" if not n else "stats"))
    out.append(_it("time", G_IDX, "مدة الفحص", INFO, "%.1f ثانية" % (time.perf_counter() - t0)))
    return out


# ------------------------------------------------------------------ الإصلاح (بدون حذف أي بيانات)
OPTIONS_SQL = ("ALTER DATABASE CURRENT SET PAGE_VERIFY CHECKSUM",
               "ALTER DATABASE CURRENT SET AUTO_CLOSE OFF",
               "ALTER DATABASE CURRENT SET AUTO_SHRINK OFF",
               "ALTER DATABASE CURRENT SET TARGET_RECOVERY_TIME = 60 SECONDS",
               "ALTER DATABASE CURRENT SET AUTO_UPDATE_STATISTICS ON",
               "ALTER DATABASE CURRENT SET AUTO_UPDATE_STATISTICS_ASYNC ON",
               "ALTER DATABASE CURRENT SET ALLOW_SNAPSHOT_ISOLATION ON")
RCSI_SQL = "ALTER DATABASE CURRENT SET READ_COMMITTED_SNAPSHOT ON WITH ROLLBACK AFTER 5 SECONDS"


def apply_options(db, ex=None):
    ex = ex or (lambda s: admin_exec(db, s))
    done, fail = 0, []
    for s in OPTIONS_SQL:
        try:
            ex(s); done += 1
        except Exception as e:
            fail.append(str(e)[:120])
    o = db_options(db) or {}
    if not int(o.get("rcsi") or 0):
        try:
            ex(RCSI_SQL); done += 1
        except Exception as e:
            fail.append("قراءة بلا انتظار: " + str(e)[:120])
    return done, fail


def apply_options_safe(db, ex=None):
    """الإعدادات التي لا تحتاج انفراداً بالقاعدة (آمنة أثناء عمل المستخدمين)."""
    ex = ex or (lambda s: admin_exec(db, s))
    done, fail = 0, []
    for s in OPTIONS_SQL:
        try:
            ex(s); done += 1
        except Exception as e:
            fail.append(str(e)[:120])
    return done, fail


def shrink_log(db, ex=None):
    ex = ex or (lambda s: admin_exec(db, s))
    o = db_options(db) or {}
    if o.get("lrw") == "LOG_BACKUP" and o.get("recovery_model_desc") == "FULL":
        ex("ALTER DATABASE CURRENT SET RECOVERY SIMPLE")      # البرنامج يأخذ نسخه الاحتياطية الكاملة بنفسه
    ex("CHECKPOINT")
    ex("DECLARE @f INT = (SELECT TOP 1 file_id FROM sys.database_files WHERE type=1); DBCC SHRINKFILE(@f, 256) WITH NO_INFOMSGS")
    return True


def repair_rebuild(db, ex=None):
    """إصلاح التلف بدون أي فقدان بيانات (REPAIR_REBUILD). يفصل الأجهزة الأخرى لحظات ثم يرجعها."""
    ex = ex or (lambda s: admin_exec(db, s))
    ex("ALTER DATABASE CURRENT SET SINGLE_USER WITH ROLLBACK IMMEDIATE; "
       "BEGIN TRY DBCC CHECKDB(0, REPAIR_REBUILD) WITH NO_INFOMSGS; END TRY BEGIN CATCH END CATCH; "
       "ALTER DATABASE CURRENT SET MULTI_USER")
    ok, msg = checkdb(db, True)
    return ok, msg


def defrag(db, ex=None):
    ex = ex or (lambda s: admin_exec(db, s))
    n = 0
    for f in health.fragmented(db):
        try:
            op = "REBUILD" if f["pct"] >= 40 else "REORGANIZE"
            ex("ALTER INDEX [%s] ON [%s] %s" % (f["idx"], f["tbl"], op)); n += 1
        except Exception:
            pass
    return n


SERVICE_PS1 = r"""$ErrorActionPreference = 'SilentlyContinue'
$svc = Get-Service -Name 'MSSQL$*' | Select-Object -First 1
if ($svc) {
  sc.exe config $svc.Name start= auto | Out-Null
  sc.exe failure $svc.Name reset= 86400 actions= restart/5000/restart/10000/restart/30000 | Out-Null
  sc.exe failureflag $svc.Name 1 | Out-Null
  if ($svc.Status -ne 'Running') { Start-Service $svc.Name }
}
sc.exe config SQLBrowser start= auto | Out-Null
Start-Service SQLBrowser
"""


def fix_service():
    """خدمة SQL تبدأ مع ويندوز وتعيد تشغيل نفسها لو توقفت (نافذة موافقة مدير ويندوز)."""
    import os, tempfile
    from . import netsys
    p = os.path.join(tempfile.gettempdir(), "aurex_sqlsvc.ps1")
    open(p, "w", encoding="utf-8-sig").write(SERVICE_PS1)
    return netsys.run_elevated(p)


def repair(db, keys, backup_fn=None, ex=None):
    """ينفّذ الإصلاحات ← [(عنوان، نتيجة)]. لا يحذف أي سجل."""
    keys = list(dict.fromkeys(k for k in keys if k)); out = []
    if any(k in keys for k in ("repair", "log")) and backup_fn:
        try:
            backup_fn(); out.append(("نسخة احتياطية قبل الإصلاح", "تمت"))
        except Exception as e:
            return [("نسخة احتياطية قبل الإصلاح", "تعذّرت — لم يُنفَّذ أي إصلاح: %s" % str(e)[:120])]
    if "multi" in keys:
        try:
            (ex or (lambda s: admin_exec(db, s)))("ALTER DATABASE CURRENT SET MULTI_USER"); out.append(("إرجاع الاستخدام لكل الأجهزة", "تم"))
        except Exception as e:
            out.append(("إرجاع الاستخدام لكل الأجهزة", "تعذّر: %s" % str(e)[:100]))
    if "repair" in keys and db.kind == "mssql":
        ok, msg = repair_rebuild(db, ex)
        out.append(("إصلاح تلف الملفات (بدون فقدان بيانات)", "تم ✔ القاعدة سليمة" if ok else "التلف أعمق من الإصلاح الآمن — استرجع آخر نسخة احتياطية سليمة (لم يُحذف شيء)"))
    if "options" in keys and db.kind == "mssql":
        n, fail = apply_options(db, ex)
        out.append(("الحماية من انقطاع الكهرباء والسرعة", "طُبّق %d إعداد%s" % (n, ("، تعذّر: " + "؛ ".join(fail)) if fail else "")))
    if "log" in keys and db.kind == "mssql":
        try:
            shrink_log(db, ex); out.append(("تصغير ملف السجل", "تم"))
        except Exception as e:
            out.append(("تصغير ملف السجل", "تعذّر: %s" % str(e)[:100]))
    if "indexes" in keys:
        out.append(("إنشاء الفهارس الناقصة", "أُنشئ %d فهرس" % health.create_indexes(db)))
    if "defrag" in keys and db.kind == "mssql":
        out.append(("إعادة ترتيب الفهارس", "رُتّب %d فهرس" % defrag(db, ex)))
    if "stats" in keys:
        ok = True
        try:
            (ex or (lambda s: admin_exec(db, s)))("EXEC sp_updatestats" if db.kind == "mssql" else "ANALYZE")
        except Exception:
            ok = False
        out.append(("تحديث الإحصائيات", "تم" if ok else "تعذّر"))
    if "service" in keys:
        try:
            out.append(("تشغيل SQL تلقائياً مع ويندوز", "تم — وافق على نافذة ويندوز" if fix_service() else "أُلغيت الموافقة"))
        except Exception as e:
            out.append(("تشغيل SQL تلقائياً مع ويندوز", "تعذّر: %s" % str(e)[:100]))
    return out


def fix_keys(results):
    return [r["fix"] for r in results if r.get("fix") and r["status"] in (WARN, BAD) and r["fix"] != "archive"]
