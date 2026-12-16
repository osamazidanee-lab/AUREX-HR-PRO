"""On-the-fly JPEG frames for the fake cameras (Pillow).

Every frame carries the camera name, channel/stream, a millisecond timestamp, a frame counter and a moving bar,
so two consecutive frames are never byte-identical and a human can see the picture is live."""
import colorsys
import datetime as _dt
import hashlib
import io
import itertools
import threading
import time

from PIL import Image, ImageDraw, ImageFont

_counter = itertools.count(1)
_font_cache = {}
_font_lock = threading.Lock()


def _font(size):
    with _font_lock:
        f = _font_cache.get(size)
        if f is None:
            try:
                f = ImageFont.load_default(size=size)       # Pillow >= 10.1: scalable built-in font
            except TypeError:
                f = ImageFont.load_default()
            _font_cache[size] = f
        return f


def _bg(name):
    h = int(hashlib.md5(name.encode("utf-8")).hexdigest()[:4], 16) / 0xFFFF
    r, g, b = colorsys.hsv_to_rgb(h, 0.55, 0.45)
    return int(r * 255), int(g * 255), int(b * 255)


def make_jpeg(name, channel=1, stream="main", size=(640, 360), quality=75, extra=None):
    """Return JPEG bytes for one live frame."""
    w, h = size
    img = Image.new("RGB", (w, h), _bg(name))
    d = ImageDraw.Draw(img)
    n = next(_counter)
    t = time.time()
    # moving bar: crosses the frame every 4 s
    x = int((t % 4.0) / 4.0 * w)
    d.rectangle([x, 0, min(w, x + max(8, w // 40)), h], fill=(255, 210, 0))
    # grid so scaling/cropping is visible
    for gx in range(0, w, max(1, w // 8)):
        d.line([gx, 0, gx, h], fill=(255, 255, 255, 40), width=1)
    for gy in range(0, h, max(1, h // 6)):
        d.line([0, gy, w, gy], fill=(255, 255, 255, 40), width=1)
    big = _font(max(12, h // 10))
    small = _font(max(10, h // 16))
    ts = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S.%f")[:-3]
    lines = [(name, big), ("CH %s  %s" % (channel, stream), small), (ts, small), ("frame #%d" % n, small)]
    if extra:
        lines.append((str(extra), small))
    y = max(4, h // 30)
    for text, f in lines:
        bbox = d.textbbox((0, 0), text, font=f)
        d.rectangle([8, y - 2, 16 + bbox[2], y + bbox[3] + 4], fill=(0, 0, 0))
        d.text((12, y), text, fill=(255, 255, 255), font=f)
        y += bbox[3] + 10
    buf = io.BytesIO()
    img.save(buf, "JPEG", quality=quality)
    return buf.getvalue()
