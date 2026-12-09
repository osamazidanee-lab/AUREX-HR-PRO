"""ألوان الوضع الليلي: نص فاتح على أسطح داكنة بتباين مقروء."""
import importlib.util, os, re

spec = importlib.util.spec_from_file_location("darkmap", os.path.join(os.path.dirname(__file__), "..", "zkdesk", "gui", "darkmap.py"))
D = importlib.util.module_from_spec(spec); spec.loader.exec_module(D)


def lum(h):
    v = [int(h[i:i + 2], 16) / 255 for i in (1, 3, 5)]
    v = [x / 12.92 if x <= 0.04045 else ((x + 0.055) / 1.055) ** 2.4 for x in v]
    return 0.2126 * v[0] + 0.7152 * v[1] + 0.0722 * v[2]


def ratio(a, b):
    x, y = sorted((lum(a), lum(b)), reverse=True)
    return (x + 0.05) / (y + 0.05)


def test_text_is_readable_on_dark_surfaces():
    backgrounds = [D.shade(c, "bg") for c in ("#FFFFFF", "#F5F8FF", "#F1F5F9", "#EFF6FF", "#DBEAFE", "#ECFDF5", "#FFF1F2", "#FEF3C7", "#EDE9FE")]
    texts = [D.shade(c, "text") for c in ("#1E293B", "#475569", "#64748B", "#1D4ED8", "#1E3A8A", "#065F46", "#BE123C", "#92400E", "#5B21B6",
                                          "#16a34a", "#ca8a04", "#dc2626", "#55636F", "#2563EB", "#047857")]
    worst = min(ratio(t, b) for t in texts for b in backgrounds)
    assert worst >= 4.5, worst


def test_convert_by_role():
    out = D.convert("QLabel { color: #1E293B; background: #FFFFFF; border: 1px solid #DBE4F5; } QPushButton#primary { background: #2563EB; color: #ffffff; }")
    assert "color: %s" % D.INK in out and "background: %s" % D.SURFACE in out and D.LINE in out
    assert "background: #2563EB; color: #ffffff" in out
    assert D.convert("font-size:10px;color:#475569") == "font-size:10px;color:%s" % D.INK2
    assert "rgba(" in D.convert("background:rgba(255,255,255,0.8)") and "255,255,255" not in D.convert("background:rgba(255,255,255,0.8)")
