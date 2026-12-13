"""حالات البصمة (الحقل punch في جدول البصمات). الأرقام تطابق مفاتيح الحالة في أجهزة ZKTeco: يضبط المستخدم على الجهاز
(قائمة «خيارات حالة الحضور») مفتاح F1..F6 لكل حالة، فتصل مع كل بصمة."""
DEFAULT, OUT, BREAK_OUT, BREAK_IN, PERMIT_OUT, PERMIT_IN = 0, 1, 2, 3, 4, 5

# رمز التصنيف (يُستعمل بالتقارير والألوان) ← الاسم
KIND_AR = {"in": "دخول", "out": "خروج", "bout": "خروج استراحة", "bin": "دخول من استراحة",
           "midout": "خروج بإذن", "midin": "رجوع من إذن", "mid": "حركة إضافية"}
KIND_COL = {"in": "#16a34a", "out": "#2563EB", "bout": "#7c3aed", "bin": "#0d9488", "midout": "#ca8a04", "midin": "#0891b2", "mid": "#ca8a04"}
STATE_KIND = {OUT: "out", BREAK_OUT: "bout", BREAK_IN: "bin", PERMIT_OUT: "midout", PERMIT_IN: "midin"}

# 100.26.0: حالات الحركة الست كما تظهر في شاشة «حالات البصمة»: (القيمة الداخلية، الاسم، رمز التصنيف)
STATES = [(DEFAULT, "حضور", "in"), (OUT, "انصراف", "out"), (BREAK_OUT, "خروج استراحة", "bout"),
          (BREAK_IN, "رجوع من الاستراحة", "bin"), (PERMIT_OUT, "خروج بإذن", "midout"), (PERMIT_IN, "رجوع من الإذن", "midin")]
# رقم الحالة على الجهاز لكل حركة. الافتراضي يطابق ZKTeco (0..5)؛ بعض الموديلات ترقّم أزرارها بشكل مختلف فتُعدَّل من الشاشة.
DEFAULT_MAP = {k: k for k, _, _ in STATES}
MAP_KEY = "punch_map"
HIK_STATUS = {"checkin": DEFAULT, "checkout": OUT, "breakout": BREAK_OUT, "breakin": BREAK_IN,
              "overtimein": PERMIT_OUT, "overtimeout": PERMIT_IN}   # Hikvision: attendanceStatus ← الحالة الداخلية


def load_map(repo):
    """{الحالة الداخلية: رقمها على الجهاز} — المحفوظ مع إكمال الناقص بالافتراضي."""
    import json
    try:
        raw = json.loads(repo.setting(MAP_KEY, "") or "{}") or {}
        got = {int(k): int(v) for k, v in raw.items() if int(k) in DEFAULT_MAP and 0 <= int(v) <= 255}
    except (ValueError, TypeError, AttributeError):
        got = {}
    return {**DEFAULT_MAP, **got}


def save_map(repo, mapping):
    """يحفظ الربط بعد التحقق: أرقام 0..255 بلا تكرار (رقمان لحركتين مختلفتين يجعلان التصنيف مستحيلاً)."""
    import json
    m = {int(k): int(v) for k, v in mapping.items() if int(k) in DEFAULT_MAP}
    if any(not 0 <= v <= 255 for v in m.values()):
        raise ValueError("رقم الحالة على الجهاز يجب أن يكون بين 0 و255")
    full = {**DEFAULT_MAP, **m}
    if len(set(full.values())) != len(full):
        raise ValueError("لا يجوز أن يتكرر رقم الجهاز لحركتين مختلفتين")
    repo.set_setting(MAP_KEY, json.dumps({str(k): v for k, v in full.items()}))
    return full


def translator(repo):
    """دالة: رقم الحالة القادم من الجهاز ← الحالة الداخلية. الرقم غير المعروف (مثل 255 = لا حالة) يصير DEFAULT
    فيُصنَّف دخولاً/خروجاً حسب الترتيب كما كان."""
    inv = {v: k for k, v in load_map(repo).items()}
    return lambda code: inv.get(int(code or 0), DEFAULT)


def count_kinds(punches):
    """[قيمة punch داخلية] ← {رمز التصنيف: العدد} لملخّص السحب."""
    out = {}
    for p in punches:
        k = next((c for v, _, c in STATES if v == int(p or 0)), "in")
        out[k] = out.get(k, 0) + 1
    return out


def summary_ar(kinds):
    """{رمز: عدد} ← «حضور 5، انصراف 3، استراحة 2…» (الأصفار لا تظهر)."""
    return "، ".join("%s %d" % (n, kinds[c]) for _, n, c in STATES if kinds.get(c))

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
