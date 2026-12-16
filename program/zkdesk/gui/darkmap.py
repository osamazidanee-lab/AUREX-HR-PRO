"""الوضع الليلي: يُشتق من تصميم النهاري نفسه بتحويل الألوان حسب دورها (خلفية/حدّ/نص)، فلا تبقى أنماط فاتحة تحت نص فاتح."""
import colorsys
import re

BG = "#0E1526"          # خلفية النوافذ
SURFACE = "#18233A"     # البطاقات والجداول والحقول
RAISED = "#222F4A"      # أزرار وأسطح مرتفعة
LINE = "#33425F"
INK = "#F1F5FF"         # النص الأساسي
INK2 = "#D5DEF0"
MUTED = "#AAB8D4"

_BG_FIXED = {"#f5f8ff": BG, "#f7f3ff": "#12172B", "#ffffff": SURFACE, "#f8faff": "#131D33", "#f8fafc": "#131D33",
             "#f1f5f9": RAISED, "#e2e8f0": "#2A3856", "#f4f6f8": RAISED}
_COLOR = re.compile(r"#[0-9a-fA-F]{6}\b|#[0-9a-fA-F]{3}\b|rgba?\([^()]*\)|\bwhite\b")
_DECL = re.compile(r"(?<![\w#])([a-z][a-z-]*)(\s*:\s*)([^;{}\"'<>]+)")


def _hex(r, g, b):
    return "#%02X%02X%02X" % (round(r * 255), round(g * 255), round(b * 255))


def _hls(h, l, s):
    return _hex(*colorsys.hls_to_rgb(h, l, s))


def shade(color, role):
    """يحوّل لوناً سداسياً (#RRGGBB) من النهاري إلى الليلي حسب الدور: bg أو line أو text."""
    x = color.lower()
    if x == "white":
        x = "#ffffff"
    if len(x) == 4:
        x = "#" + "".join(c * 2 for c in x[1:])
    r, g, b = (int(x[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, b)
    if role == "text":
        if l >= 0.6:
            return color
        if s < 0.35:
            return INK if l < 0.3 else INK2 if l < 0.42 else MUTED
        return _hls(h, 0.78, min(s, 0.9))
    if role == "line":
        if l < 0.6:
            return color
        return LINE if (s < 0.25 or l > 0.88) else _hls(h, 0.36, min(s, 0.45))
    if x in _BG_FIXED:
        return _BG_FIXED[x]
    if l >= 0.8:
        if l >= 0.965:
            return _hls(h, 0.16, 0.34)
        return RAISED if s < 0.2 else _hls(h, 0.18, min(s, 0.45))
    if l >= 0.6 and s < 0.35:
        return "#3A4763"
    return color


def _one(value, role):
    def rep(m):
        t = m.group(0)
        if not t.startswith("rgb"):
            return shade(t, role)
        parts = [p.strip() for p in t[t.index("(") + 1:-1].split(",")]
        try:
            r, g, b = (int(p) for p in parts[:3])
        except ValueError:
            return t
        new = shade("#%02x%02x%02x" % (r, g, b), role)
        a = parts[3] if len(parts) > 3 else "1"
        if role == "text" and "." in a:
            a = str(max(float(a), 0.5))
        return "rgba(%d,%d,%d,%s)" % (int(new[1:3], 16), int(new[3:5], 16), int(new[5:7], 16), a)
    return _COLOR.sub(rep, value)


def _lum(x):
    def ch(v):
        v /= 255.0
        return v / 12.92 if v <= 0.03928 else ((v + 0.055) / 1.055) ** 2.4
    return 0.2126 * ch(int(x[1:3], 16)) + 0.7152 * ch(int(x[3:5], 16)) + 0.0722 * ch(int(x[5:7], 16))


def ratio(a, b):
    """نسبة التباين (WCAG) بين لونين سداسيين."""
    la, lb = sorted((_lum(_norm(a)), _lum(_norm(b))), reverse=True)
    return (la + 0.05) / (lb + 0.05)


def _norm(c):
    c = c.strip().lower()
    if c == "white":
        return "#ffffff"
    if c.startswith("rgb"):
        p = [x.strip() for x in c[c.index("(") + 1:-1].split(",")]
        return "#%02x%02x%02x" % tuple(int(float(v)) for v in p[:3])
    if len(c) == 4:
        return "#" + "".join(ch * 2 for ch in c[1:])
    return c


def _bg_of(body):
    """لون الخلفية الصريح بقاعدة (متوسط ألوان التدرّج) — None لو الخلفية شفافة/مش محددة."""
    cols = []
    for m in _DECL.finditer(body):
        if "background" in m.group(1):
            for c in _COLOR.findall(m.group(3)):
                if c.startswith("rgba") and c.rstrip(")").split(",")[-1].strip() in ("0", "0.0"):
                    continue
                try:
                    cols.append(_norm(c))
                except (ValueError, IndexError):
                    pass
    if not cols:
        return None
    rgb = [sum(int(c[i:i + 2], 16) for c in cols) // len(cols) for i in (1, 3, 5)]
    return "#%02x%02x%02x" % tuple(rgb)


def _body(css):
    """يحوّل قاعدة وحدة (بلا أقواس). 100.39.1: لو الخلفية بتضل فاتحة بالليلي (ذهبي، أصفر، أخضر فاتح…)
    النص ما بيتفتّح — منختار بين لونه الأصلي والمحوَّل اللي بيعطي تباين أعلى فوق الخلفية."""
    def rep(m):
        prop = m.group(1)
        if prop in ("color", "selection-color"):
            role = "text"
        elif "background" in prop:
            role = "bg"
        elif prop.startswith("border") or prop == "gridline-color":
            role = "line"
        else:
            return m.group(0)
        return prop + m.group(2) + _one(m.group(3), role)
    out = _DECL.sub(rep, css)
    bg = _bg_of(out)
    if bg is None or _lum(bg) < 0.25:
        return out
    # 100.39.1: الخلفية فاتحة حتى بالليلي — النص الأصلي (الغامق) هو الأوضح
    orig = {m.group(1): m.group(3) for m in _DECL.finditer(css) if m.group(1) in ("color", "selection-color")}

    def fix(m):
        prop = m.group(1)
        if prop not in orig:
            return m.group(0)
        try:
            a, b = _norm(_COLOR.search(orig[prop]).group(0)), _norm(_COLOR.search(m.group(3)).group(0))
        except (AttributeError, ValueError, IndexError):
            return m.group(0)
        return prop + m.group(2) + (orig[prop] if ratio(a, bg) > ratio(b, bg) else m.group(3))
    return _DECL.sub(fix, out)


_RULE = re.compile(r"\{([^{}]*)\}")


def convert(css):
    """يحوّل ورقة أنماط (QSS كاملة أو نمطاً مضمّناً) إلى ألوان ليلية."""
    if "{" not in css:
        return _body(css)
    return _RULE.sub(lambda m: "{" + _body(m.group(1)) + "}", css)


def fit(color, bg, need=4.5):
    """100.39.1: نفس اللون (نفس الدرجة والتشبّع) بس أغمق فوق خلفية فاتحة أو أفتح فوق خلفية غامقة،
    لحد ما يوصل تباينه مع الخلفية لـ need (WCAG). بيرجع #RRGGBB."""
    c, b = _norm(color), _norm(bg)
    if ratio(c, b) >= need:
        return c.upper()
    r, g, bb = (int(c[i:i + 2], 16) / 255 for i in (1, 3, 5))
    h, l, s = colorsys.rgb_to_hls(r, g, bb)
    step = -0.02 if _lum(b) > 0.18 else 0.02
    out = c
    for _ in range(50):
        l = min(1.0, max(0.0, l + step)); out = _hls(h, l, s).lower()
        if ratio(out, b) >= need or l in (0.0, 1.0):
            break
    return out.upper()
