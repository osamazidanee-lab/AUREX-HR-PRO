"""أداة قياس الأداء (ليست جزءاً من البرنامج المثبَّت): تنشئ قاعدة SQLite كبيرة واقعية عبر مخطط البرنامج وواجهة Repo نفسها.

الاستعمال:
    python tools/perf_seed.py OUT.db [--emps 500] [--months 12] [--photos 0.4] [--audit 200000]

ما تنشئه: 10 أقسام، 4 ورديات + نظام تناوب، N موظف (رواتب وهواتف مشفّرة، ثلثهم بصورة شخصية JPEG واقعية)،
جهازا بصمة، ~4 بصمات لكل موظف لكل يوم عمل لعدد من الأشهر (عبر repo.add_punches بدفعات كما يفعل السحب)،
بعضها خروج/رجوع بإذن، عطل رسمية، إجازات، سلف، تعديلات رواتب، سجل تدقيق كبير.
المفتاح الرئيسي ثابت (KEY أدناه) — للقياس فقط.
"""
import argparse, base64, os, random, sys, time
from datetime import date, datetime, timedelta

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

KEY = bytes(range(32))


def _photo_b64(seed):
    """صورة JPEG 800×800 تقريباً كما يحفظها حوار الموظف (pm.scaled(800) + JPEG 85) — بلا Qt: ضوضاء ملوّنة مضغوطة."""
    try:
        from PySide6.QtGui import QImage, QColor, QPainter
        from PySide6.QtCore import QBuffer, QByteArray
        from PySide6.QtWidgets import QApplication
        if QApplication.instance() is None:
            os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
            _photo_b64.app = QApplication([])
        img = QImage(800, 800, QImage.Format_RGB32)
        rnd = random.Random(seed)
        p = QPainter(img)
        for _ in range(400):
            p.fillRect(rnd.randrange(800), rnd.randrange(800), rnd.randrange(10, 120), rnd.randrange(10, 120),
                       QColor(rnd.randrange(256), rnd.randrange(256), rnd.randrange(256)))
        p.end()
        ba = QByteArray(); buf = QBuffer(ba); buf.open(QBuffer.WriteOnly); img.save(buf, "JPEG", 85)
        return base64.b64encode(bytes(ba)).decode()
    except Exception:
        return base64.b64encode(os.urandom(90000)).decode()


def seed(path, emps=500, months=12, photos=0.4, audit=200000, end=None, quiet=False):
    from zkdesk import schema
    from zkdesk.repo import Repo
    from zkdesk.sqlsrv import Db
    if os.path.exists(path):
        os.remove(path)
    t0 = time.time()
    db = Db.sqlite(path); schema.create(db); r = Repo(db, KEY)
    say = (lambda *a: None) if quiet else (lambda *a: print("[%6.1fs]" % (time.time() - t0), *a, flush=True))
    rnd = random.Random(42)
    depts = [r.add_department("قسم %d" % i, "Dept %d" % i) for i in range(10)]
    shifts = [r.add_shift("صباحي", "08:00", "16:00"), r.add_shift("مسائي", "14:00", "22:00"),
              r.add_shift("ليلي", "22:00", "06:00"), r.add_shift("إداري", "09:00", "17:00", weekend="4")]
    pid = r.save_pattern(None, "تناوب 2/1", [shifts[0], shifts[0], 0])
    dev1 = r.save_device(None, "مدخل رئيسي", "10.0.0.11"); dev2 = r.save_device(None, "المستودع", "10.0.0.12")
    say("departments/shifts/devices")
    pics = [_photo_b64(i) for i in range(8)]
    say("photo size ~%d KB (base64)" % (len(pics[0]) // 1024))
    for i in range(1, emps + 1):
        kw = dict(code=str(i), name_ar="موظف تجريبي %d" % i, name_en="Employee %d" % i, dept_id=depts[i % 10],
                  shift_id=shifts[i % 4] if i % 25 else None, hire_date="2020-01-01",
                  salary_type="monthly" if i % 3 else "hourly", base_salary=3000 + i, hourly_rate=15 + i % 7, allowances=200,
                  phone="0599%06d" % i, national_id="40%07d" % i, email="e%d@example.com" % i,
                  contract_end=(date.today() + timedelta(days=i % 400)).isoformat())
        if i % 25 == 0:
            kw.update(pattern_id=pid, pattern_start="2025-01-01")
        if rnd.random() < photos:
            kw["photo_b64"] = pics[i % len(pics)]
        r.add_employee(**kw)
    say("%d employees" % emps)
    end = end or date.today()
    start = date(end.year, end.month, 1)
    for _ in range(months - 1):
        start = (start - timedelta(days=1)).replace(day=1)
    hol = set()
    d = start
    while d <= end:
        if d.day in (1,) and d.month in (1, 5):
            r.add_holiday(d.isoformat(), "عطلة"); hol.add(d)
        d += timedelta(days=1)
    total = 0
    d = start
    batch = {dev1: [], dev2: []}
    while d <= end:
        if d.weekday() not in (4, 5) and d not in hol:
            for i in range(1, emps + 1):
                if rnd.random() < 0.05:            # غياب
                    continue
                dev = dev1 if i % 3 else dev2
                ds = d.isoformat()
                h0 = 7 + (i % 4 == 1) * 6
                t_in = "%s %02d:%02d:%02d" % (ds, h0 + (rnd.random() < 0.2), rnd.randrange(60), rnd.randrange(60))
                t_br = "%s %02d:%02d:%02d" % (ds, h0 + 4, rnd.randrange(0, 20), rnd.randrange(60))
                t_bk = "%s %02d:%02d:%02d" % (ds, h0 + 4, rnd.randrange(30, 59), rnd.randrange(60))
                t_out = "%s %02d:%02d:%02d" % (ds, h0 + 8, rnd.randrange(60), rnd.randrange(60))
                perm = rnd.random() < 0.02
                batch[dev] += [(str(i), t_in, 1, 0), (str(i), t_br, 1, 4 if perm else 2), (str(i), t_bk, 1, 5 if perm else 3), (str(i), t_out, 1, 1)]
        nd = d + timedelta(days=1)
        if nd.month != d.month or nd > end:
            for dev, rows in batch.items():
                total += r.add_punches(dev, rows)
            batch = {dev1: [], dev2: []}
            say("punches through %s: %d" % (d.isoformat(), total))
        d = nd
    ids = [e["id"] for e in db.q("SELECT id FROM employees")]
    for k in range(emps):
        a = start + timedelta(days=rnd.randrange(max(1, (end - start).days)))
        r.add_leave(rnd.choice(ids), rnd.choice(["annual", "sick", "unpaid"]), a.isoformat(), (a + timedelta(days=rnd.randrange(1, 5))).isoformat(), status="approved")
    for k in range(emps // 5):
        r.add_loan(rnd.choice(ids), 1200, 100, start.strftime("%Y-%m"))
    m = end.strftime("%Y-%m")
    for k in range(emps // 2):
        r.add_adjustment(rnd.choice(ids), m, rnd.choice(["bonus", "deduction", "overtime"]), 50, 2)
    say("leaves/loans/adjustments")
    now = datetime.now()
    rows = [((now - timedelta(seconds=audit - j)).strftime("%Y-%m-%d %H:%M:%S"), "admin", "عملية تجريبية رقم %d" % j) for j in range(audit)]
    db.many("INSERT INTO audit(ts,usr,what) VALUES(?,?,?)", rows)
    say("audit %d" % audit)
    db.raw.execute("ANALYZE"); db.raw.commit()
    db.close()
    say("done: %s (%.1f MB), %d punches" % (path, os.path.getsize(path) / 1e6, total))
    return total


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--emps", type=int, default=500)
    ap.add_argument("--months", type=int, default=12)
    ap.add_argument("--photos", type=float, default=0.4)
    ap.add_argument("--audit", type=int, default=200000)
    a = ap.parse_args()
    seed(a.out, a.emps, a.months, a.photos, a.audit)
