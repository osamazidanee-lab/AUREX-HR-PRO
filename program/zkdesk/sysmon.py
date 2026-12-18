# -*- coding: utf-8 -*-
"""100.52.0 — قراءات أداء الجهاز لشريط «أداء الجهاز» بأعلى الشاشة الرئيسية (بلا واجهة: يُختبر وحده).

- الذاكرة (RAM): النسبة المستخدمة من ذاكرة الجهاز، والمستخدم/الكلي بالجيجابايت.
- المعالج (CPU): نسبة استخدام المعالج للجهاز كله منذ القراءة السابقة.
- البرنامج: زمن استجابة واجهة البرنامج (تأخر حلقة الأحداث بالمللي ثانية) وذاكرة البرنامج نفسه.
- الشبكة: سرعة التنزيل والرفع الحالية (بايت/ثانية) منذ القراءة السابقة.

المصدر الأساسي psutil (موجود بنسخة ويندوز المبنية)، وبدونه: واجهات ويندوز مباشرة (ctypes) أو /proc على لينكس.
أي قراءة غير متاحة ترجع None فيظهر مكانها «—» بدل ما يتعطّل الشريط."""
import os
import sys
import time

try:                                              # اختياري
    import psutil as _ps
except Exception:                                 # pragma: no cover - حسب الجهاز
    _ps = None


class Sampler:
    """يحسب السرعات والنِّسَب بالفرق بين قراءتين متتاليتين."""

    def __init__(self):
        self._cpu = None          # (idle, total)
        self._net = None          # (t, recv, sent)
        self.lag_ms = None        # يضبطه الشريط من مؤقّت الواجهة

    # ---------------- الذاكرة
    @staticmethod
    def ram():
        """(النسبة المستخدمة %، المستخدم GB، الكلي GB) أو None."""
        try:
            if _ps is not None:
                m = _ps.virtual_memory()
                return (float(m.percent), (m.total - m.available) / 1073741824.0, m.total / 1073741824.0)
        except Exception:
            pass
        if sys.platform == "win32":
            try:
                import ctypes

                class MS(ctypes.Structure):
                    _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                                ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                                ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
                st = MS(); st.dwLength = ctypes.sizeof(MS)
                if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(st)):
                    tot = st.ullTotalPhys / 1073741824.0
                    return (float(st.dwMemoryLoad), (st.ullTotalPhys - st.ullAvailPhys) / 1073741824.0, tot)
            except Exception:
                return None
            return None
        try:
            info = {}
            with open("/proc/meminfo") as f:
                for line in f:
                    k, _, v = line.partition(":")
                    info[k.strip()] = float(v.split()[0]) * 1024
            tot, av = info["MemTotal"], info.get("MemAvailable", info.get("MemFree", 0.0))
            return (100.0 * (tot - av) / tot, (tot - av) / 1073741824.0, tot / 1073741824.0)
        except Exception:
            return None

    # ---------------- المعالج
    def _cpu_times(self):
        if sys.platform == "win32":
            import ctypes

            class FT(ctypes.Structure):
                _fields_ = [("lo", ctypes.c_ulong), ("hi", ctypes.c_ulong)]
            i, k, u = FT(), FT(), FT()
            if not ctypes.windll.kernel32.GetSystemTimes(ctypes.byref(i), ctypes.byref(k), ctypes.byref(u)):
                return None
            v = lambda x: (x.hi << 32) | x.lo
            return (v(i), v(k) + v(u))                # وقت النواة يشمل وقت الخمول
        with open("/proc/stat") as f:
            parts = [float(x) for x in f.readline().split()[1:]]
        idle = parts[3] + (parts[4] if len(parts) > 4 else 0.0)
        return (idle, sum(parts))

    def cpu(self):
        """نسبة استخدام المعالج % منذ القراءة السابقة (أول قراءة تحضّر فقط) أو None."""
        try:
            if _ps is not None:
                v = _ps.cpu_percent(interval=None)
                if self._cpu is None:
                    self._cpu = (0, 0); return None
                return float(v)
        except Exception:
            pass
        try:
            t = self._cpu_times()
        except Exception:
            t = None
        if t is None:
            return None
        prev, self._cpu = self._cpu, t
        if prev is None:
            return None
        di, dt = t[0] - prev[0], t[1] - prev[1]
        if dt <= 0:
            return None
        return max(0.0, min(100.0, 100.0 * (1.0 - di / dt)))

    # ---------------- الشبكة
    @staticmethod
    def _net_bytes():
        if _ps is not None:
            try:
                c = _ps.net_io_counters()
                return (float(c.bytes_recv), float(c.bytes_sent))
            except Exception:
                pass
        if sys.platform != "win32":
            try:
                rx = tx = 0.0
                with open("/proc/net/dev") as f:
                    for line in f.readlines()[2:]:
                        name, _, rest = line.partition(":")
                        if name.strip() == "lo":
                            continue
                        p = rest.split(); rx += float(p[0]); tx += float(p[8])
                return (rx, tx)
            except Exception:
                return None
        return None

    def net(self):
        """(تنزيل بايت/ث، رفع بايت/ث) منذ القراءة السابقة أو None."""
        b = self._net_bytes()
        if b is None:
            return None
        now = time.monotonic(); prev, self._net = self._net, (now, b[0], b[1])
        if prev is None or now - prev[0] < 0.2:
            return None
        dt = now - prev[0]
        return (max(0.0, (b[0] - prev[1]) / dt), max(0.0, (b[1] - prev[2]) / dt))

    # ---------------- البرنامج
    @staticmethod
    def app_mem_mb():
        try:
            if _ps is not None:
                return _ps.Process().memory_info().rss / 1048576.0
        except Exception:
            pass
        try:
            with open("/proc/self/statm") as f:
                return int(f.read().split()[1]) * os.sysconf("SC_PAGE_SIZE") / 1048576.0
        except Exception:
            return None

    def read(self):
        """كل القراءات مرة وحدة (للشريط)."""
        return {"ram": self.ram(), "cpu": self.cpu(), "net": self.net(), "lag": self.lag_ms, "app_mb": self.app_mem_mb()}


def level(kind, v):
    """ok / warn / bad لكل قراءة (لتلوين النقطة)."""
    if v is None:
        return "na"
    if kind in ("ram", "cpu"):
        return "bad" if v >= 90 else ("warn" if v >= 75 else "ok")
    if kind == "lag":
        return "bad" if v >= 250 else ("warn" if v >= 80 else "ok")
    return "ok"


def fmt_rate(bps):
    """سرعة الشبكة مقروءة: ك.ب/ث أو م.ب/ث (الوحدة تُترجم بالواجهة)."""
    if bps is None:
        return "—"
    if bps >= 1048576:
        return "%.1f MB/s" % (bps / 1048576.0)
    if bps >= 1024:
        return "%.0f KB/s" % (bps / 1024.0)
    return "%.0f B/s" % bps


def lag_word(ms):
    """وصف سرعة البرنامج."""
    if ms is None:
        return "—"
    return "سريع" if ms < 80 else ("متوسط" if ms < 250 else "بطيء")
