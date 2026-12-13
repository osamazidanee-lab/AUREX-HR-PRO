"""100.27.0: حجم أيقونات الشاشة الرئيسية وخطوطها — تلقائي حسب الشاشة أو يدوي من «المظهر والألوان».

القيم نسب مئوية (100 = الحجم الأساسي). 0 بالإعداد = تلقائي حسب عرض الشاشة. لكل قيمة حد أدنى وأعلى، والفحص
fits() يخبر المستخدم إن كان الحجم المختار أكبر من مساحة شاشته (فتُقصّ الأسماء أو تقل الأيقونات بالسطر)."""

ICON_KEY, FONT_KEY, LIVE_KEY, WALL_KEY = "home_icon_pct", "home_font_pct", "live_card", "live_wall_card"
ICON_MIN, ICON_MAX = 80, 160
FONT_MIN, FONT_MAX = 90, 170
LIVE_SIZES = (("compact", "صغيرة (عدد أكبر)"), ("normal", "متوسطة"), ("large", "كبيرة"))
MIN_TILES = 3            # أقل عدد أيقونات بالسطر داخل المجموعة قبل أن نعتبر الحجم «لا يناسب»


def screen_factor(width=None):
    """تكبير تلقائي حسب العرض المنطقي للشاشة: لابتوب 1366 = 100%، Full HD ≈ 112%، 2K ≈ 125%، 4K ≈ 140%."""
    if width is None:
        try:
            from PySide6.QtGui import QGuiApplication
            width = QGuiApplication.primaryScreen().availableGeometry().width()
        except Exception:
            width = 1366
    if width < 1500:
        return 1.0
    if width < 1900:
        return 1.12
    if width < 2500:
        return 1.25
    return 1.4


def _pct(repo, key, lo, hi, width=None):
    try:
        v = int(float(repo.setting(key, "0") or 0))
    except (ValueError, TypeError):
        v = 0
    if v <= 0:
        v = round(100 * screen_factor(width))
    return max(lo, min(hi, v))


def icon_pct(repo, width=None):
    return _pct(repo, ICON_KEY, ICON_MIN, ICON_MAX, width)


def font_pct(repo, width=None):
    return _pct(repo, FONT_KEY, FONT_MIN, FONT_MAX, width)


def is_auto(repo):
    return (repo.setting(ICON_KEY, "0") or "0") in ("0", "") and (repo.setting(FONT_KEY, "0") or "0") in ("0", "")


def save(repo, icon=None, font=None, auto=False):
    """auto=True يرجع للتلقائي. القيم خارج الحدود تُقصّ للحد."""
    if auto:
        repo.set_setting(ICON_KEY, "0"); repo.set_setting(FONT_KEY, "0"); return
    if icon is not None:
        repo.set_setting(ICON_KEY, max(ICON_MIN, min(ICON_MAX, int(icon))))
    if font is not None:
        repo.set_setting(FONT_KEY, max(FONT_MIN, min(FONT_MAX, int(font))))


def metrics(ip, fp):
    """أبعاد البلاطة: (حجم الأيقونة، خط الاسم px، أقل عرض للبلاطة، ارتفاعها) — الاسم يتسع سطرين دائماً."""
    icon = round(46 * ip / 100)
    label = max(12, round(13 * fp / 100))
    line = round(label * 1.32)
    tile_w = max(round(100 * ip / 100), round(label * 7.6))
    tile_h = 6 + icon + 5 + 2 * line + 8
    return icon, label, tile_w, tile_h


def layout(avail_w, ip, fp, gap=10, pad=16):
    """(أعمدة المجموعات، أيقونات بالسطر) لعرض متاح. نفضّل 3 مجموعات بالعرض إن اتسعت كل منها لـ4 أيقونات على الأقل."""
    _, _, tw, _ = metrics(ip, fp)
    for gc, need in ((3, 4), (2, MIN_TILES)):
        pw = (avail_w - gap * (gc - 1)) / gc
        per = int((pw - pad) // tw)
        if per >= need:
            return gc, min(per, 8)
    return 1, max(1, min(8, int((avail_w - pad) // tw)))


def fits(avail_w, ip, fp):
    """(يناسب؟، رسالة). لا يناسب إذا لم تتسع حتى مجموعة واحدة بعرض الشاشة لـ3 أيقونات بالسطر."""
    gc, per = layout(avail_w, ip, fp)
    if gc == 1 and per < MIN_TILES:
        return False, "هذا الحجم أكبر من مساحة شاشتك — بعد هذا الحد لا يزبط العرض (تقل الأيقونات بالسطر وتُقصّ الأسماء). صغّر الأيقونة أو الخط."
    if gc == 1:
        return True, "مناسب، لكن المجموعات صارت عموداً واحداً — ستحتاج النزول لتحت."
    return True, "مناسب لشاشتك ✓"


def max_icon_fit(avail_w, fp):
    """أكبر نسبة أيقونة تبقى مناسبة لهذا العرض والخط."""
    best = ICON_MIN
    for ip in range(ICON_MIN, ICON_MAX + 1, 5):
        if fits(avail_w, ip, fp)[0]:
            best = ip
    return best
