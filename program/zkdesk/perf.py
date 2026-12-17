# -*- coding: utf-8 -*-
"""مسجّل العمليات البطيئة (100.51.0) — منطق بلا واجهة.

كل استعلام على قاعدة البيانات (q/x/many/insert) وكل فتح صفحة بيتقاس وقته. أي عملية أبطأ من الحد:
- على خيط الواجهة (اللي بيجمّد الشاشة): أكثر من GUI_MS
- بالخلفية: أكثر من BG_MS
بتنسجّل باسم المكان اللي طلبها (الملف والدالة) ونص الاستعلام مختصر — بلا أي قيم أو بيانات موظفين.

السجل بيتحفظ بملف صغير على نفس الجهاز (perf.log) بحد أقصى للحجم، فما بيضيف أي حمل على قاعدة البيانات.
القياس نفسه رخيص جداً (طرح وقتين)؛ البحث عن اسم المكان بيصير بس للعمليات البطيئة."""
import json
import os
import re
import sys
import threading
import time
from collections import deque
from datetime import datetime, timedelta

GUI_MS = 150.0          # خيط الواجهة: أكثر من هيك المستخدم بيحس بتعليقة
BG_MS = 1500.0          # الخلفية (سحب، تقارير، صيانة): أكثر من هيك بيستاهل نشوفه
PAGE_MS = 400.0         # فتح صفحة أبطأ من هيك
MAX_BYTES = 512 * 1024  # حجم الملف قبل التدوير (نسخة واحدة قديمة perf.log.1)
KEEP = 400              # آخر كم عملية بالذاكرة

_lock = threading.Lock()
_recent = deque(maxlen=KEEP)
_enabled = True
_SKIP = ("sqlsrv.py", "perf.py", "contextlib.py", "threading.py")
_NUM = re.compile(r"\b\d+\b")
_WS = re.compile(r"\s+")
_IN = re.compile(r"\((\s*\?\s*,)+\s*\?\s*\)")


def _dir():
    return os.environ.get("ZK_DESK_DIR") or os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~/.local/share"), "ZKAttendancePro4")


def path():
    return os.path.join(_dir(), "perf.log")


def enable(on=True):
    global _enabled
    _enabled = bool(on)


def norm_sql(sql):
    """نص الاستعلام مختصراً وبلا أرقام ثابتة: IN (?,?,?…) ← IN (…)، والأرقام ← N (حتى تتجمّع نفس العملية)."""
    s = _WS.sub(" ", str(sql or "")).strip()
    s = _IN.sub("(…)", s)
    s = _NUM.sub("N", s)
    return s[:180]


def _caller():
    """أول مكان بالبرنامج طلب العملية (خارج طبقة قاعدة البيانات) ← 'module.func:line'.
    لو في صفحة واجهة بالسلسلة بنضيفها كمان (gui/xxx) لأنها اللي المستخدم شافها."""
    try:
        f = sys._getframe(1)
    except ValueError:
        return ""
    first, page = "", ""
    n = 0
    while f is not None and n < 40:
        fn = f.f_code.co_filename.replace("\\", "/")
        base = fn.rsplit("/", 1)[-1]
        if "zkdesk" in fn and base not in _SKIP:
            tag = "%s.%s:%d" % (base[:-3] if base.endswith(".py") else base, f.f_code.co_name, f.f_lineno)
            if not first:
                first = tag
            if "/gui/" in fn and not page:
                page = tag
                break
        f = f.f_back; n += 1
    if page and page != first:
        return "%s ← %s" % (page, first)
    return first or page


def _on_gui():
    return threading.current_thread() is threading.main_thread()


def limit_ms(gui=None):
    return GUI_MS if (_on_gui() if gui is None else gui) else BG_MS


def record(kind, what, ms, gui=None, where=None, now=None):
    """يسجّل عملية لو تجاوزت الحد. يرجع True لو انسجّلت. ما بيرمي استثناء أبداً."""
    if not _enabled:
        return False
    try:
        gui = _on_gui() if gui is None else gui
        lim = PAGE_MS if kind == "page" else (GUI_MS if gui else BG_MS)
        if ms < lim:
            return False
        e = {"t": (now or datetime.now()).strftime("%Y-%m-%d %H:%M:%S"), "k": kind, "ms": round(float(ms), 1),
             "ui": 1 if gui else 0, "w": where if where is not None else _caller(),
             "q": what if kind == "page" else norm_sql(what)}
        with _lock:
            _recent.append(e)
            _append(e)
        return True
    except Exception:
        return False


def _append(e):
    try:
        p = path()
        os.makedirs(os.path.dirname(p), exist_ok=True)
        try:
            if os.path.getsize(p) > MAX_BYTES:
                os.replace(p, p + ".1")
        except OSError:
            pass
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps(e, ensure_ascii=False) + "\n")
    except Exception:
        pass


class timed:
    """with perf.timed("page", "employees"): …  — يقيس ويسجّل لو بطيء."""

    def __init__(self, kind, what, gui=None):
        self.kind, self.what, self.gui = kind, what, gui

    def __enter__(self):
        self.t0 = time.perf_counter(); return self

    def __exit__(self, *a):
        self.ms = (time.perf_counter() - self.t0) * 1000.0
        record(self.kind, self.what, self.ms, self.gui)
        return False


def load(days=7, now=None):
    """كل العمليات المسجلة آخر days يوم (من الملف + القديم المدوَّر)."""
    since = ((now or datetime.now()) - timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
    out = []
    for p in (path() + ".1", path()):
        try:
            with open(p, encoding="utf-8") as f:
                for line in f:
                    try:
                        e = json.loads(line)
                    except ValueError:
                        continue
                    if isinstance(e, dict) and str(e.get("t", "")) >= since:
                        out.append(e)
        except OSError:
            continue
    return out


def summary(days=7, top=20, now=None, rows=None):
    """تجميع حسب (المكان، العملية) ← مرتبة حسب الوقت الكلي الضايع:
    [{where, what, kind, n, ui, avg, max, total, last}]"""
    agg = {}
    for e in (load(days, now) if rows is None else rows):
        key = (e.get("w", ""), e.get("q", ""), e.get("k", ""))
        a = agg.setdefault(key, {"where": key[0], "what": key[1], "kind": key[2], "n": 0, "ui": 0, "max": 0.0, "total": 0.0, "last": ""})
        ms = float(e.get("ms") or 0)
        a["n"] += 1; a["ui"] += int(e.get("ui") or 0); a["total"] += ms
        a["max"] = max(a["max"], ms); a["last"] = max(a["last"], str(e.get("t", "")))
    out = sorted(agg.values(), key=lambda a: a["total"], reverse=True)[:top]
    for a in out:
        a["avg"] = a["total"] / max(1, a["n"])
    return out


def clear():
    with _lock:
        _recent.clear()
        for p in (path(), path() + ".1"):
            try:
                os.remove(p)
            except OSError:
                pass


def health_item(now=None, rows=None):
    """بند لفحص صحة النظام: عدد العمليات البطيئة آخر 24 ساعة وأبطأ مكان."""
    rows = load(1, now) if rows is None else rows
    ui = [e for e in rows if e.get("ui")]
    if not rows:
        return ("ok", "ولا عملية بطيئة آخر 24 ساعة")
    top = summary(rows=rows, top=1)[0]
    st = "warn" if len(ui) >= 20 or top["max"] >= 3000 else "ok"
    return (st, "%d عملية أبطأ من الحد آخر 24 ساعة (%d منها جمّدت الشاشة) — الأبطأ: %s (%.0f ms)"
            % (len(rows), len(ui), (top["where"] or top["what"])[:70], top["max"]))


def report_line(now=None):
    """سطر للتقرير الليلي (تيليجرام)."""
    s = summary(1, 3, now)
    if not s:
        return "العمليات البطيئة: ولا وحدة آخر 24 ساعة ✔"
    return "العمليات البطيئة آخر 24 ساعة: " + " | ".join(
        "%s ×%d (أقصى %.0f ms)" % ((a["where"] or a["what"])[:50], a["n"], a["max"]) for a in s)


# ------------------------------------------------------------------ زمن التشغيل
START_KEY = "perf_startups"


def note_startup(repo, secs, keep=10):
    """يحفظ زمن فتح البرنامج (آخر keep مرات) — للمقارنة بفحص الصحة."""
    try:
        old = [float(x) for x in (repo.setting(START_KEY, "") or "").split(",") if x.strip()]
    except ValueError:
        old = []
    old = (old + [round(float(secs), 1)])[-keep:]
    repo.set_setting(START_KEY, ",".join("%.1f" % x for x in old))
    return old


def startup_item(repo):
    """(حالة، نص) لزمن التشغيل: آخر مرة مقابل المعتاد (الوسيط)."""
    try:
        vals = [float(x) for x in (repo.setting(START_KEY, "") or "").split(",") if x.strip()]
    except ValueError:
        vals = []
    if not vals:
        return None
    last = vals[-1]
    srt = sorted(vals[:-1]) or [last]
    med = srt[len(srt) // 2]
    st = "warn" if (last > 25) or (len(vals) >= 3 and last > med * 1.6 and last - med > 4) else "ok"
    return (st, "آخر فتح %.1f ثانية (المعتاد %.1f ثانية)%s" % (last, med, " — أبطأ من العادة" if st == "warn" else ""))


def cpu_percent(interval=0.3):
    """استهلاك المعالج للبرنامج نفسه (%) أو None لو مش متاح."""
    try:
        import psutil
        p = psutil.Process()
        return p.cpu_percent(interval=interval) / max(1, psutil.cpu_count() or 1)
    except Exception:
        return None
