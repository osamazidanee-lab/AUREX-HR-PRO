# -*- coding: utf-8 -*-
"""100.19.0 — مراقبة الشبكة الدائمة:
  • سجل جودة الشبكة: كل جهاز يسجّل كل 5 دقائق زمن وصوله للسيرفر وسرعة رد القاعدة ← رسم على مدار اليوم يبيّن
    إيمتا وبأي جهاز بيصير البطء (يُحفظ 30 يوماً).
  • مؤشر اتصال مباشر (أخضر/أصفر/أحمر + الزمن) للشريط العلوي.
  • تنبيهات تيليجرام من السيرفر الرئيسي: انقطاع SQL Server، جهاز فرعي انقطع خلال ساعات الدوام، شبكة بطيئة.
  • صيانة ليلية تلقائية: كل ليلة فهارس + ترتيب + إحصائيات، وكل أسبوع فحص سلامة كامل، وتقرير على تيليجرام."""
import time
from datetime import datetime, timedelta

from . import netsys

KEEP_DAYS = 30
SAMPLE_MIN = 5
SLOW_MS, WARN_MS = 120.0, 25.0

MSSQL = ("IF OBJECT_ID('net_quality') IS NULL CREATE TABLE net_quality(id INT IDENTITY PRIMARY KEY, host NVARCHAR(100) NOT NULL, "
         "ts NVARCHAR(19) NOT NULL, tcp_ms FLOAT NULL, sql_ms FLOAT NULL, ok INT NOT NULL DEFAULT 1)")
MSSQL_IX = "IF NOT EXISTS (SELECT 1 FROM sys.indexes WHERE name='ix_netq_ts') CREATE INDEX ix_netq_ts ON net_quality(ts, host)"
SQLITE = ("CREATE TABLE IF NOT EXISTS net_quality(id INTEGER PRIMARY KEY AUTOINCREMENT, host TEXT NOT NULL, ts TEXT NOT NULL, "
          "tcp_ms REAL NULL, sql_ms REAL NULL, ok INTEGER NOT NULL DEFAULT 1)")
SQLITE_IX = "CREATE INDEX IF NOT EXISTS ix_netq_ts ON net_quality(ts, host)"


def _esc(s):                                   # 100.51.1: اسم جهاز/فرع فيه «&» أو «<» كان يرفضه تيليجرام
    return str(s or "").replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def ensure(db):
    ms = db.kind == "mssql"
    db.x(MSSQL if ms else SQLITE)
    db.x(MSSQL_IX if ms else SQLITE_IX)


# ------------------------------------------------------------------ القياس
def measure(db, server_host=None, server_port=None, probe=None):
    """(tcp_ms, sql_ms) — قياس خفيف جداً (3 استعلامات)."""
    from .health import tcp_ms
    t = None
    if server_host:
        t = (probe or tcp_ms)(server_host, server_port or netsys.SQL_PORT, 2.0)
    s = []
    for _ in range(3):
        a = time.perf_counter()
        try:
            db.one("SELECT 1 AS x"); s.append((time.perf_counter() - a) * 1000.0)
        except Exception:
            pass
    return (round(t, 1) if t is not None else None), (round(sorted(s)[len(s) // 2], 1) if s else None)


def level(sql_ms, ok=True):
    """حالة المؤشر: ok / slow / down"""
    if not ok or sql_ms is None:
        return "down"
    return "ok" if sql_ms <= WARN_MS else ("slow" if sql_ms <= SLOW_MS * 4 else "down")


def record(db, host, tcp_ms, sql_ms, now=None):
    now = now or datetime.now()
    try:
        db.x("INSERT INTO net_quality(host, ts, tcp_ms, sql_ms, ok) VALUES(?,?,?,?,?)",
             (host[:100], now.strftime("%Y-%m-%d %H:%M:%S"), tcp_ms, sql_ms, 1 if sql_ms is not None else 0))
        return True
    except Exception:
        return False


def trim(db, now=None, days=KEEP_DAYS):
    cut = ((now or datetime.now()) - timedelta(days=days)).strftime("%Y-%m-%d 00:00:00")
    try:
        return db.x("DELETE FROM net_quality WHERE ts<?", (cut,))
    except Exception:
        return 0


def series(db, day, bucket_min=15):
    """رسم اليوم: {host: [(دقيقة من بداية اليوم, sql_ms أو None)]} مجمّعة كل bucket_min."""
    a, b = day + " 00:00:00", day + " 23:59:59"
    try:
        rows = db.q("SELECT host, ts, sql_ms, ok FROM net_quality WHERE ts>=? AND ts<=? ORDER BY ts", (a, b))
    except Exception:
        return {}
    acc = {}
    for r in rows:
        ts = str(r["ts"])
        m = int(ts[11:13]) * 60 + int(ts[14:16]); k = m // bucket_min * bucket_min
        acc.setdefault(r["host"], {}).setdefault(k, []).append(None if not r["ok"] else r["sql_ms"])
    out = {}
    for h, d in acc.items():
        pts = []
        for k in sorted(d):
            vals = [v for v in d[k] if v is not None]
            pts.append((k, round(sum(vals) / len(vals), 1) if vals else None))
        out[h] = pts
    return out


def worst(db, day):
    """أسوأ الأوقات: [(host, «HH:MM», ms أو انقطاع)] مرتبة."""
    out = []
    for h, pts in series(db, day).items():
        for m, v in pts:
            if v is None or v > WARN_MS:
                out.append((h, "%02d:%02d" % (m // 60, m % 60), v))
    out.sort(key=lambda x: -(x[2] if x[2] is not None else 1e9))
    return out[:12]


def summary(db, day):
    """لكل جهاز: متوسط، أعلى، عدد الانقطاعات، عدد القياسات."""
    out = {}
    for h, pts in series(db, day, 5).items():
        vals = [v for _, v in pts if v is not None]
        out[h] = {"avg": round(sum(vals) / len(vals), 1) if vals else None, "max": max(vals) if vals else None,
                  "down": len([1 for _, v in pts if v is None]), "n": len(pts)}
    return out


# ------------------------------------------------------------------ التنبيهات (السيرفر الرئيسي)
class Alerts:
    """يجمع التنبيهات ويمنع التكرار (كل نوع لكل جهاز مرة كل 6 ساعات). يحتفظ بإعداد تيليجرام بالذاكرة
    حتى يقدر يبلّغ لو توقف SQL Server نفسه (القاعدة لا تُقرأ وقتها)."""

    def __init__(self, repo, sender=None):
        self.repo, self.sent, self.fails = repo, {}, 0
        self.conf = None
        self.sender = sender
        self.refresh_conf()

    def refresh_conf(self):
        try:
            from . import tgreport
            c = tgreport.conf(self.repo)
            if c.get("token") and c.get("chat"):
                self.conf = c
        except Exception:
            pass

    def enabled(self):
        try:
            return (self.repo.setting("net_alerts", "1") or "1") == "1"
        except Exception:
            return True                    # القاعدة متوقفة: نستعمل آخر قيمة (مفعّل افتراضياً)

    def _send(self, key, text, now):
        last = self.sent.get(key)
        if last and (now - last).total_seconds() < 6 * 3600:
            return False
        self.sent[key] = now
        try:                                                     # 100.21.0: نفس التنبيه يصل لجوال المدير كإشعار
            import re as _re
            from . import events
            import html as _h; plain = _h.unescape(_re.sub(r"<[^>]+>", "", text))   # 100.51.1: «R&amp;D» → «R&D» بإشعار الجوال
            title, _, rest = plain.partition("\n")
            events.push(self.repo, "server", title.strip(" 🔴🟠🟡✅⚠️🛠"), rest.strip(), now)
        except Exception:
            pass
        if not self.conf:
            return True
        try:
            if self.sender:
                self.sender(text)
            else:
                from . import tgreport
                tgreport.send(self.conf["token"], self.conf["chat"], text)
            return True
        except Exception:
            return False

    def beat(self, db_ok, now=None):
        """نتيجة نبضة السيرفر الرئيسي نفسه: بعد فشلين متتاليين ← «SQL Server متوقف»؛ وعند الرجوع ← «رجع يعمل»."""
        now = now or datetime.now()
        if db_ok:
            if self.fails >= 2:
                self.sent.pop("sql_down", None)
                self._send("sql_up", "✅ <b>رجع SQL Server يعمل</b> — %s\nالأجهزة الفرعية تعيد الاتصال تلقائياً." % netsys.hostname(), now)
            self.fails = 0
            return None
        self.fails += 1
        if self.fails == 2 and self.enabled():
            self.sent.pop("sql_up", None)
            return self._send("sql_down", "🔴 <b>SQL Server متوقف على السيرفر</b> — %s\nكل الأجهزة الفرعية لا تستطيع العمل الآن. تأكد أن خدمة SQL Server تعمل." % netsys.hostname(), now)
        return None

    def check(self, db, now=None, hours="07:00-18:00"):
        """أجهزة فرعية انقطعت خلال الدوام + شبكة بطيئة (آخر 15 دقيقة)."""
        now = now or datetime.now()
        if not self.enabled():
            return []
        from . import perms
        out = []
        try:
            hours = self.repo.setting("net_alert_hours", hours) or hours
        except Exception:
            pass
        if perms.hours_ok(hours, now):
            for c in netsys.clients(db, now):
                if c.get("role") == "main" or c.get("online"):
                    continue
                try:
                    ls = datetime.strptime(str(c["last_seen"])[:19], "%Y-%m-%d %H:%M:%S")
                except ValueError:
                    continue
                if ls.date() == now.date() and (now - ls).total_seconds() <= 30 * 60:      # كان شغّالاً اليوم وانقطع حديثاً
                    if self._send("off:" + c["host"], "🟠 <b>جهاز فرعي انقطع عن السيرفر</b>: %s%s\nآخر اتصال %s" % (
                            _esc(c["host"]), (" (%s)" % _esc(c["site"])) if c.get("site") else "", str(c["last_seen"])[11:16]), now):
                        out.append("off:" + c["host"])
        since = (now - timedelta(minutes=15)).strftime("%Y-%m-%d %H:%M:%S")
        try:
            rows = db.q("SELECT host, AVG(sql_ms) AS a, COUNT(*) AS n FROM net_quality WHERE ts>=? AND ok=1 GROUP BY host", (since,))
        except Exception:
            rows = []
        for r in rows:
            if r["a"] is not None and float(r["a"]) > SLOW_MS and int(r["n"] or 0) >= 2:
                if self._send("slow:" + r["host"], "🟡 <b>بطء في الشبكة</b>: الجهاز %s — متوسط رد القاعدة %.0f ms آخر 15 دقيقة.\nافتح «فحص الشبكة وقاعدة SQL» لمعرفة السبب." % (_esc(r["host"]), float(r["a"])), now):
                    out.append("slow:" + r["host"])
        return out


# ------------------------------------------------------------------ الصيانة الليلية
def maint_due(get, now=None):
    """هل حان وقت الصيانة الليلية؟ (مرة يومياً بعد الساعة المحددة، الافتراضي 02:30)."""
    now = now or datetime.now()
    if (get("maint_auto", "1") or "1") != "1":
        return False
    at = get("maint_at", "02:30") or "02:30"
    try:
        hh, mm = (int(x) for x in at.split(":"))
    except ValueError:
        hh, mm = 2, 30
    if (now.hour, now.minute) < (hh, mm) or now.hour >= 7:
        return False
    return get("maint_last", "") != now.date().isoformat()


HEAL_KEYS = ("indexes", "stats", "log", "multi")


def auto_heal(repo, check_fn=None, ex=None, fixer=None):
    """100.20.0: صيانة تلقائية أثناء العمل (كل 30 دقيقة على السيرفر): فحص خفيف بلا CHECKDB، وإصلاح فوري لكل ما
    لا يزعج المستخدمين (فهارس، إحصائيات، سجل متضخّم، إعدادات الحماية والسرعة، وضع مستخدم واحد عالق).
    التلف أو «قراءة بلا انتظار» تُؤجَّل للصيانة الليلية (تحتاج فصل الأجهزة لحظات) ← (ما أُصلح، تنبيه أو None)."""
    from . import sqldoctor
    db = repo.db
    res = (check_fn or (lambda: sqldoctor.check(db, False, checkdb_fn=lambda d, deep: (True, ""))))()
    keys = set(sqldoctor.fix_keys(res))
    alert = None
    if keys & {"repair"} or any(r["key"] == "state" and r["status"] == sqldoctor.BAD for r in res):
        repo.set_setting("heal_repair", "1")
        alert = "⚠️ <b>مشكلة في قاعدة SQL</b> — %s\nسيتم إصلاحها تلقائياً الليلة (مع نسخة احتياطية أولاً)." % "، ".join(
            r["title"] for r in res if r["status"] == sqldoctor.BAD)
    if "options" in keys:
        repo.set_setting("heal_options", "1")
    now_keys = [k for k in HEAL_KEYS if k in keys]
    done = []
    if now_keys:
        done = (fixer or (lambda k: sqldoctor.repair(db, k, ex=ex)))(now_keys)
    if "options" in keys and db.kind == "mssql":                  # بلا «قراءة بلا انتظار» (تحتاج انفراد) — تلك ليلاً
        n, _ = sqldoctor.apply_options_safe(db, ex)
        done.append(("إعدادات الحماية والسرعة", "طُبّق %d" % n))
    return done, alert


def nightly(repo, now=None, checkdb_fn=None, ex=None, backup_fn=None):
    """صيانة ليلية بلا حذف أي بيانات ← (عناوين، نص تقرير)."""
    from . import health, sqldoctor
    now = now or datetime.now(); db = repo.db
    t0 = time.perf_counter(); lines = []
    if db.kind == "mssql":
        try:
            n, fail = sqldoctor.apply_options(db, ex)               # تشمل «قراءة بلا انتظار» — الليل الوقت المناسب
            lines.append("إعدادات الحماية والسرعة: %d%s" % (n, (" (تعذّر: %s)" % "؛ ".join(fail)[:100]) if fail else ""))
        except Exception as e:
            lines.append("إعدادات الحماية والسرعة: تعذّر (%s)" % str(e)[:60])
    try:
        lines.append("الفهارس الناقصة: أُنشئ %d" % health.create_indexes(db))
    except Exception as e:
        lines.append("الفهارس: تعذّر (%s)" % str(e)[:60])
    if db.kind == "mssql":
        try:
            lines.append("ترتيب الفهارس: %d" % sqldoctor.defrag(db, ex))
        except Exception as e:
            lines.append("ترتيب الفهارس: تعذّر (%s)" % str(e)[:60])
    try:
        (ex or (lambda s: sqldoctor.admin_exec(db, s)))("EXEC sp_updatestats" if db.kind == "mssql" else "ANALYZE")
        lines.append("الإحصائيات: محدّثة")
    except Exception:
        lines.append("الإحصائيات: تعذّر")
    lines.append("سجل جودة الشبكة: حُذفت قياسات أقدم من %d يوم (%d)" % (KEEP_DAYS, trim(db, now) or 0))
    try:                                                     # 100.51.0: أرشفة تلقائية (مرة بالشهر)
        a = health.auto_archive(repo, now)
        if a is not None:
            lines.append("الأرشفة التلقائية: نُقلت %s بصمة أقدم من %s للأرشيف" % ("{:,}".format(a[0]), a[1]))
    except Exception as e:
        lines.append("الأرشفة التلقائية: تعذّرت (%s)" % str(e)[:60])
    try:
        from . import perf
        lines.append(perf.report_line(now))
    except Exception:
        pass
    weekly = now.weekday() == 4                              # الجمعة: فحص سلامة كامل
    need = (repo.setting("heal_repair", "0") or "0") == "1"
    if weekly or need:
        ok, msg = (checkdb_fn or sqldoctor.checkdb)(db, True)
        if ok is False and db.kind == "mssql":
            out = sqldoctor.repair(db, ["repair"], backup_fn, ex)                 # 100.20.0: إصلاح آمن تلقائي (نسخة أولاً)
            lines.append("فحص السلامة: وُجد تلف ← " + " · ".join("%s: %s" % (t, r) for t, r in out))
        else:
            lines.append("فحص السلامة الكامل: " + ("سليم ✔" if ok else ("لا صلاحية" if ok is None else "⚠ " + msg[:120])))
        repo.set_setting("heal_repair", "0")
    lines.append("المدة: %.0f ثانية" % (time.perf_counter() - t0))
    repo.set_setting("maint_last", now.date().isoformat())
    repo.set_setting("maint_report", now.strftime("%Y-%m-%d %H:%M") + " | " + " · ".join(lines))
    text = "🛠 <b>الصيانة الليلية — AUREX HR PRO</b>\n" + "\n".join("• " + x for x in lines)
    return lines, text
