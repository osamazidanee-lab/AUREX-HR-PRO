"""حالات البصمة (الحقل punch في جدول البصمات). الأرقام تطابق مفاتيح الحالة في أجهزة ZKTeco: يضبط المستخدم على الجهاز
(قائمة «خيارات حالة الحضور») مفتاح F1..F6 لكل حالة، فتصل مع كل بصمة."""
DEFAULT, OUT, BREAK_OUT, BREAK_IN, PERMIT_OUT, PERMIT_IN = 0, 1, 2, 3, 4, 5

# رمز التصنيف (يُستعمل بالتقارير والألوان) ← الاسم
KIND_AR = {"in": "دخول", "out": "خروج", "bout": "خروج استراحة", "bin": "دخول من استراحة",
           "midout": "خروج بإذن", "midin": "رجوع من إذن", "mid": "حركة إضافية"}
KIND_COL = {"in": "#16a34a", "out": "#2563EB", "bout": "#7c3aed", "bin": "#0d9488", "midout": "#ca8a04", "midin": "#0891b2", "mid": "#ca8a04"}
STATE_KIND = {BREAK_OUT: "bout", BREAK_IN: "bin", PERMIT_OUT: "midout", PERMIT_IN: "midin"}

# خيارات الإدخال اليدوي: (النص، قيمة punch)
CHOICES = [("تلقائي (دخول/خروج حسب الترتيب)", DEFAULT), ("دخول", DEFAULT), ("خروج", OUT), ("خروج استراحة", BREAK_OUT),
           ("دخول من استراحة", BREAK_IN), ("خروج بإذن", PERMIT_OUT), ("رجوع من إذن", PERMIT_IN)]


def pairs(rows, start_state, end_state):
    """rows: [(ts 'YYYY-MM-DD HH:MM:SS', punch)] مرتّبة زمنياً لموظف واحد. تُرجع [(بداية، نهاية|None)] — خروج ثم أول رجوع بعده.
    خروج بلا رجوع يُرجَع بنهاية None (يقرّرها المستدعي)."""
    out, cur = [], None
    for ts, st in rows:
        if st == start_state and cur is None:
            cur = ts
        elif st == end_state and cur is not None:
            out.append((cur, ts)); cur = None
    if cur is not None:
        out.append((cur, None))
    return out
