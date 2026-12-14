"""100.31.0 — «الدائرة الملكية» (التصميم المعتمد): إطار ذهبي معدني مثل ساعة فاخرة بعلامات محفورة وأحجار كريمة،
نقوش «غيوشيه» ذهبية دقيقة تدور ببطء، أشعة شمسية خفيفة، وميض يمشي على الإطار، ونجوم صغيرة تلمع.
وضعان: ليلي (كحلي ملكي وذهب) ونهاري (عاجي وذهب). lux=True لشاشة التفعيل: ثمانية أحجار وحلقة لآلئ داخلية.
الطبقات الثابتة (النقوش والأشعة) تُرسم مرة واحدة وتُخزَّن، والحركة تدوير فقط — خفيف على أي جهاز."""
import math

from PySide6.QtCore import QPointF, QRectF, Qt
from PySide6.QtGui import QColor, QConicalGradient, QFont, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient

from . import fonts

_CACHE = {}


def is_dark():
    """الوضع الحالي للبرنامج (theme.DARK)؛ قبل تطبيق الثيم يُقرأ من لوحة ألوان التطبيق."""
    try:
        from . import theme
        return bool(getattr(theme, "DARK", False))
    except Exception:
        return False


def _font(px, bold=True):
    f = QFont(fonts.family()); f.setPixelSize(max(1, int(px))); f.setBold(bold); return f


def _layer(diam, dark):
    """نقوش الغيوشيه + الأشعة الشمسية على شفاف بقطر diam (مخزّنة)."""
    key = (int(diam), bool(dark))
    pm = _CACHE.get(key)
    if pm is not None:
        return pm
    dpr = 2.0; n = int(diam * dpr); pm = QPixmap(n, n); pm.fill(Qt.transparent)
    p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.scale(dpr, dpr); p.translate(diam / 2, diam / 2)
    R = diam / 2
    # أشعة شمسية رفيعة جداً
    ray = QColor(255, 255, 255, 5) if dark else QColor(19, 35, 74, 7)
    p.setPen(Qt.NoPen); p.setBrush(ray)
    for i in range(0, 180, 2):
        a = math.radians(i * 2); b = math.radians(i * 2 + 2)
        path = QPainterPath(QPointF(0, 0)); path.lineTo(math.cos(a) * R, math.sin(a) * R); path.lineTo(math.cos(b) * R, math.sin(b) * R); path.closeSubpath()
        p.drawPath(path)
    p.setBrush(Qt.NoBrush)
    # الوردة الكبيرة (36 خطاً)
    col = QColor(233, 196, 106, 34) if dark else QColor(168, 120, 31, 40)
    p.setPen(QPen(col, .7))
    for k in range(36):
        ph = k / 36 * 2 * math.pi; path = QPainterPath()
        for s in range(0, 629):
            a = s / 100.0; r = R * (.66 + .1 * math.sin(9 * a + ph) + .037 * math.sin(23 * a - 2 * ph))
            pt = QPointF(math.cos(a) * r, math.sin(a) * r)
            path.lineTo(pt) if s else path.moveTo(pt)
        path.closeSubpath(); p.drawPath(path)
    # الوردة الصغيرة (24 خطاً)
    col2 = QColor(150, 180, 255, 26) if dark else QColor(19, 35, 74, 20)
    p.setPen(QPen(col2, .7))
    for k in range(24):
        ph = k / 24 * 2 * math.pi; path = QPainterPath()
        for s in range(0, 629):
            a = s / 100.0; r = R * (.4 + .058 * math.sin(12 * a + ph))
            pt = QPointF(math.cos(a) * r, math.sin(a) * r)
            path.lineTo(pt) if s else path.moveTo(pt)
        path.closeSubpath(); p.drawPath(path)
    p.end(); pm.setDevicePixelRatio(dpr)
    if len(_CACHE) > 8:
        _CACHE.clear()
    _CACHE[key] = pm
    return pm


def _metal(c, rot, dark):
    g = QConicalGradient(c, rot)
    st = ("#7A5414", "#FFE9A8", "#B8862B", "#FFF6D6", "#8A6018", "#F2C75C", "#7A5414") if dark else \
         ("#9A6C1C", "#FFE9A8", "#C99A3D", "#FFF8E0", "#A87A22", "#F2C75C", "#9A6C1C")
    for i, s in enumerate(st):
        g.setColorAt(i / (len(st) - 1), QColor(s))
    return g


def paint(p, rect, t=0.0, version="", dark=None, lux=False, logo_y=None):
    """يرسم الدائرة الملكية داخل rect ويرجع مستطيل الدائرة كاملة. logo_y: مركز الشعار (لهالة ذهبية خلفه)."""
    dark = is_dark() if dark is None else bool(dark)
    d = min(rect.width(), rect.height()) - 8; c = rect.center(); R = d / 2
    bez = max(9.0, R * .046)                                          # سماكة الإطار الذهبي
    outer = QRectF(c.x() - R, c.y() - R, d, d)
    p.save(); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen)
    # ظل ناعم
    for k, a in ((6, 20), (3, 30)):
        p.setBrush(QColor(0, 0, 0, a if dark else a // 2)); p.drawEllipse(outer.adjusted(-k + 3, -k + 6, k - 3, k + 2))
    fr = R - bez; face = QRectF(c.x() - fr, c.y() - fr, fr * 2, fr * 2)
    # الوجه
    fg = QRadialGradient(QPointF(c.x(), c.y() - fr * .35), fr * 1.25)
    if dark:
        fg.setColorAt(0, QColor("#1F3D86")); fg.setColorAt(.55, QColor("#122A5E")); fg.setColorAt(1, QColor("#081532"))
    else:
        fg.setColorAt(0, QColor("#FFFFFF")); fg.setColorAt(.6, QColor("#FBF7EE")); fg.setColorAt(1, QColor("#F1E8D4"))
    p.setBrush(fg); p.drawEllipse(face)
    clip = QPainterPath(); clip.addEllipse(face); p.save(); p.setClipPath(clip)
    lay = _layer(int(fr * 2), dark)
    p.save(); p.translate(c); p.rotate(-t * 2.0); p.drawPixmap(QRectF(-fr, -fr, fr * 2, fr * 2), lay, QRectF(lay.rect())); p.restore()
    # هالة الشعار
    if logo_y is not None:
        hg = QRadialGradient(QPointF(c.x(), logo_y), fr * .42)
        hg.setColorAt(0, QColor(255, 211, 107, 72 if dark else 90)); hg.setColorAt(1, QColor(255, 211, 107, 0))
        p.setBrush(hg); p.drawEllipse(QPointF(c.x(), logo_y), fr * .42, fr * .42)
    # موجات ذهبية بالأسفل
    gold_line = (233, 196, 106) if dark else (168, 120, 31)
    for k in range(3):
        path = QPainterPath(); x = face.left()
        while x <= face.right():
            y = c.y() + fr * .82 + k * fr * .024 + math.sin(x * .018 + t * .9 + k) * fr * .02
            path.lineTo(x, y) if x > face.left() else path.moveTo(x, y); x += 5
        p.setPen(QPen(QColor(*gold_line, int(255 * (.22 - k * .06))), 1.2)); p.setBrush(Qt.NoBrush); p.drawPath(path)
    # نجوم تلمع
    for i in range(26):
        ang = i * 2.4 + t * .05; rr = fr * (.3 + ((i * 53) % 230) / 380.0)
        x, y = c.x() + math.cos(ang) * rr, c.y() + math.sin(ang) * rr; a = max(0.0, math.sin(t * 1.6 + i * 1.7))
        if a < .05:
            continue
        sc = QColor(255, 230, 160, int(205 * a)) if dark else QColor(201, 154, 61, int(180 * a))
        p.setPen(Qt.NoPen); p.setBrush(sc); p.save(); p.translate(x, y); p.rotate(45); p.drawRect(QRectF(-1.2, -1.2, 2.4, 2.4)); p.restore()
        if a > .8:
            sc.setAlpha(int(255 * (a - .8) * 3)); p.setPen(QPen(sc, .8)); p.drawLine(QPointF(x - 6, y), QPointF(x + 6, y)); p.drawLine(QPointF(x, y - 6), QPointF(x, y + 6))
    p.restore()
    # خط داخلي رفيع
    p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(255, 233, 168, 150) if dark else QColor(168, 120, 31, 140), 1)); p.drawEllipse(face)
    if lux:                                                            # شاشة التفعيل: حلقة لآلئ ذهبية داخلية
        lr = fr - 10
        p.setPen(QPen(QColor(233, 196, 106, 120) if dark else QColor(168, 120, 31, 110), .8)); p.drawEllipse(c, lr, lr)
        for i in range(72):
            a = i / 72 * 2 * math.pi + t * .04
            p.setPen(Qt.NoPen); p.setBrush(QColor(255, 236, 180, 200) if dark else QColor(184, 134, 43, 190))
            p.drawEllipse(QPointF(c.x() + math.cos(a) * (lr - 5), c.y() + math.sin(a) * (lr - 5)), 1.3, 1.3)
    # الإطار الذهبي المعدني
    ring = QPainterPath(); ring.addEllipse(outer); ring.addEllipse(face); ring.setFillRule(Qt.OddEvenFill)
    p.setPen(Qt.NoPen); p.setBrush(_metal(c, t * 8.6, dark)); p.drawPath(ring)
    p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(60, 40, 5, 110) if dark else QColor(90, 60, 10, 85), bez * .55)); p.drawEllipse(c, R - bez * .5, R - bez * .5)
    # علامات محفورة على الإطار
    p.save(); p.translate(c); p.rotate(t * 2.9)
    for i in range(120):
        big, mid = i % 10 == 0, i % 5 == 0; L = bez * (.95 if big else .68 if mid else .4)
        col = QColor("#FFF6D6") if dark else QColor("#5A3D05")
        if not big:
            col.setAlpha(190 if dark else 150)
        p.setPen(QPen(col, 1.8 if big else .9)); p.drawLine(QPointF(0, -(R - 1.5)), QPointF(0, -(R - 1.5) + L)); p.rotate(3)
    # أحجار كريمة
    gems = 8 if lux else 4
    for i in range(gems):
        p.save(); p.rotate(i * 360 / gems + 45); p.translate(0, -(R - bez * .5)); p.rotate(45); s = bez * .62
        gg = QLinearGradient(-s, -s, s, s); gg.setColorAt(0, QColor("#FFFFFF")); gg.setColorAt(.5, QColor("#9FC3FF" if dark else "#13234A")); gg.setColorAt(1, QColor("#3A6EE8" if dark else "#24407F"))
        p.setBrush(gg); p.setPen(QPen(QColor("#FFF6D6"), 1)); p.drawRect(QRectF(-s / 2, -s / 2, s, s)); p.restore()
    p.restore()
    # وميض يمشي على الإطار
    ga = t * .7; gx, gy = c.x() + math.cos(ga) * (R - bez * .5), c.y() + math.sin(ga) * (R - bez * .5)
    gl = QRadialGradient(QPointF(gx, gy), bez * 3.4); gl.setColorAt(0, QColor(255, 255, 240, 235)); gl.setColorAt(.3, QColor(255, 240, 190, 90)); gl.setColorAt(1, QColor(255, 240, 190, 0))
    p.setPen(Qt.NoPen); p.setBrush(gl); p.drawEllipse(QPointF(gx, gy), bez * 3.4, bez * 3.4)
    p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor(233, 196, 106, 90) if dark else QColor(168, 120, 31, 90), 1)); p.drawEllipse(outer.adjusted(-5, -5, 5, 5))
    if version:
        p.setFont(_font(max(10, R * .03))); p.setPen(QColor("#E9C46A" if dark else "#A8781F"))
        p.drawText(QRectF(face.left(), face.bottom() - fr * .14, face.width(), fr * .07), Qt.AlignCenter, "◆  %s  ◆" % version)
    p.restore()
    return outer


def paint_logo_ring(p, c, s, t, dark=None):
    """حلقتان ذهبيتان حول الشعار ونقطتا ضوء تدوران عليها وقوس ذهبي يمشي."""
    dark = is_dark() if dark is None else bool(dark)
    p.save(); p.setRenderHint(QPainter.Antialiasing); r1, r2 = s * .41, s * .48
    gold = QColor("#E9C46A") if dark else QColor("#A8781F")
    p.setBrush(Qt.NoBrush); g1 = QColor(gold); g1.setAlpha(150); p.setPen(QPen(g1, 1.2)); p.drawEllipse(c, r1, r1)
    pen = QPen(g1, 1.2, Qt.CustomDashLine); pen.setDashPattern([1.5, 4]); p.setPen(pen); p.drawEllipse(c, r2, r2)
    for k in range(2):
        a = t * .9 + k * math.pi; x, y = c.x() + math.cos(a) * r1, c.y() + math.sin(a) * r1
        g = QRadialGradient(QPointF(x, y), 11); g.setColorAt(0, QColor(255, 245, 200, 255)); g.setColorAt(1, QColor(255, 215, 120, 0))
        p.setPen(Qt.NoPen); p.setBrush(g); p.drawEllipse(QPointF(x, y), 11, 11)
    a0 = -t * 34.0
    p.setBrush(Qt.NoBrush); p.setPen(QPen(QColor("#FFD36B") if dark else QColor("#C99A3D"), 3, Qt.SolidLine, Qt.RoundCap))
    p.drawArc(QRectF(c.x() - r2, c.y() - r2, r2 * 2, r2 * 2), int(a0 * 16), int(-52 * 16))
    p.restore()
