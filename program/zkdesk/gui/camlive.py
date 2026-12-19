"""100.42.0 — نافذة البث المباشر لكاميرات القسم (بلا تسجيل ولا حفظ، وبلا حمل بالخلفية).

• البث: Qt Multimedia (QMediaPlayer + QVideoSink، محرّك FFmpeg تبع PySide6) على البث الخفيف (sub-stream) افتراضياً.
  بيبلّش بس لما تنفتح النافذة، وبيوقف وبيتحرّر لحظة ما تتسكّر، أو إذا ضلّت مصغّرة على شريط المهام أكثر من 30 ثانية.
  ما في بث بالخلفية، ولا إطار بينكتب على القرص، ولا تسجيل، ولا تخزين مؤقت فوق اللي بيعمله Qt بالأصل.
• البديل: إذا Qt Multimedia مش موجودة أو البث ما عطى صورة خلال ~6 ثواني → صورة HTTP (snapshot) مرتين بالثانية
  بخيط خلفي بمصادقة Digest، بالذاكرة بس.
• حمل قليل: مشغّل واحد لكل نافذة (الكاميرا الظاهرة بس)، وأقصى شي 4 نوافذ مفتوحة مع بعض.
• «تصوير»: الإطار الحالي بينحفظ PNG على سطح المكتب الحقيقي (حتى لو OneDrive) — هاد الشي الوحيد اللي بينحفظ."""
import os
import sys
import threading
import time
from datetime import datetime

from PySide6.QtCore import QObject, QRectF, QSize, Qt, QTimer, QUrl, Signal
from PySide6.QtGui import QColor, QFont, QImage, QPainter, QPainterPath
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from .. import cameras as C
from ..i18n import T
from . import design2, fonts

RTSP_TIMEOUT_MS = 6000          # البث ما عطى صورة خلال هالمدة → البديل (صور HTTP)
RTSP_GRACE_MS = 6000            # البث انفتح (الكاميرا ردّت) بس أول إطار متأخّر (انتظار key-frame) → مهلة إضافية مرة وحدة
HIDDEN_STOP_MS = 30000          # مصغّرة أكثر من هيك → وقف البث وتحرير المشغّل
SNAP_EVERY = 0.5                # صورتين بالثانية بالبديل
FORCE_SNAPSHOT = False          # للاختبارات/التشخيص: البديل مباشرة
OPEN = []                       # النوافذ المفتوحة (الحد MAX_VIEWS)

# RTSP عبر TCP (UDP بيضيّع حزم على الواي فاي/VPN وبيعطي صورة مشوّهة). محرّك FFmpeg تبع Qt بيقرا هالمتغيّر وقت فتح الرابط.
os.environ.setdefault("QT_FFMPEG_RTSP_TRANSPORT", "tcp")

NAVY, NAVY2, GOLD, GOLD_L = "#0B1736", "#13244F", "#E9C46A", "#FFE08A"


def multimedia_ok():
    try:
        from PySide6.QtMultimedia import QMediaPlayer, QVideoSink  # noqa: F401
        return True
    except Exception:
        return False


# ---------------------------------------------------------------- 100.43.0: رفض كلمة السر عبر RTSP
# Qt بيبعت للبرنامج «Could not open file» بس، وسبب الرفض (401 Unauthorized) بيطلع بسجل FFmpeg تبع Qt. منسمع لهالسجل
# حتى نعرف إنه رفض دخول (ونوقف بلا محاولة تانية — Hikvision وDahua بيقفلوا الكاميرا بعد كم محاولة غلط).
_FF_AUTH = {"t": 0.0}
_HOOKED = [False, None]


def _hook_qt_log():
    if _HOOKED[0]:
        return
    try:
        from PySide6.QtCore import qInstallMessageHandler
    except Exception:
        return

    def handler(mode, ctx, msg):
        m = str(msg or "")
        if "401" in m and ("unauthor" in m.lower() or "authoriz" in m.lower()):
            _FF_AUTH["t"] = time.monotonic()
        prev = _HOOKED[1]
        if prev is not None:
            prev(mode, ctx, msg)
        else:
            try:
                sys.stderr.write(m + "\n")
            except Exception:
                pass
    _HOOKED[1] = qInstallMessageHandler(handler); _HOOKED[0] = True


# ---------------------------------------------------------------- المصادر
class RtspSource(QObject):
    """بث RTSP عبر QMediaPlayer → QVideoSink. بلا صوت، بلا تسجيل. stop() بيوقف وبيحرّر فوراً."""
    frame = Signal(QImage)
    failed = Signal(str)

    def __init__(self, url, parent=None):
        super().__init__(parent); self.url = url; self.player = self.sink = None; self._got = False; self._last = 0.0
        self._grace = False
        self._timer = QTimer(self); self._timer.setSingleShot(True); self._timer.timeout.connect(self._timeout)

    def start(self):
        from PySide6.QtMultimedia import QMediaPlayer, QVideoSink
        _hook_qt_log(); self._t0 = time.monotonic()
        self.player = QMediaPlayer(self); self.sink = QVideoSink(self)
        self.player.setVideoSink(self.sink)
        try:                                                        # Qt 6.10+: بث مباشر بأقل تأخير وتخزين (نسخة 6.7 لويندوز سيرفر ما فيها)
            from PySide6.QtMultimedia import QPlaybackOptions
            o = QPlaybackOptions(); o.setPlaybackIntent(QPlaybackOptions.PlaybackIntent.LowLatencyStreaming)
            o.setNetworkTimeout(5000); self.player.setPlaybackOptions(o)
        except Exception:
            pass
        self.sink.videoFrameChanged.connect(self._on_frame)
        self.player.errorOccurred.connect(self._err)
        self.player.mediaStatusChanged.connect(self._status)
        self.player.setSource(QUrl(self.url)); self.player.play()
        self._timer.start(RTSP_TIMEOUT_MS)

    def _on_frame(self, fr):
        if self.player is None or fr is None or not fr.isValid():
            return
        t = time.monotonic()
        if self._got and t - self._last < 0.06:                     # ~15 إطار بالثانية للرسم بس (أقل معالجة)
            return
        img = fr.toImage()
        if img.isNull():
            return
        self._last = t
        if not self._got:
            self._got = True; self._timer.stop()
        self.frame.emit(img)

    def _err(self, *a):
        msg = C.redact(str(a[-1] if a else ""))
        if _FF_AUTH["t"] >= getattr(self, "_t0", 0.0) and not C.auth_failed(msg):          # السبب الحقيقي من سجل FFmpeg
            msg = (msg + " — " if msg else "") + C.AUTH_ERR
        if not self._got:
            self._timer.stop(); self.failed.emit(msg or "RTSP")

    def _status(self, st):
        from PySide6.QtMultimedia import QMediaPlayer
        if (not self._got and not self._grace and self._timer.isActive()
                and st in (QMediaPlayer.MediaStatus.LoadedMedia, QMediaPlayer.MediaStatus.BufferingMedia,
                           QMediaPlayer.MediaStatus.BufferedMedia)):
            self._grace = True; self._timer.start(self._timer.remainingTime() + RTSP_GRACE_MS)

    def _timeout(self):
        if not self._got:
            self.failed.emit(T("البث ما بلّش خلال 6 ثواني"))

    def stop(self):
        self._timer.stop()
        p, s = self.player, self.sink
        self.player = self.sink = None
        if p is not None:
            try:
                p.errorOccurred.disconnect(); p.mediaStatusChanged.disconnect(); s.videoFrameChanged.disconnect()
            except Exception:
                pass
            try:
                p.stop(); p.setSource(QUrl()); p.setVideoSink(None)
            except Exception:
                pass
            p.deleteLater()
        if s is not None:
            s.deleteLater()

    @property
    def active(self):
        return self.player is not None


class SnapshotSource(QObject):
    """البديل: صورة HTTP كل نص ثانية بخيط خلفي (Digest). الصور بالذاكرة بس."""
    frame = Signal(QImage)
    failed = Signal(str)

    def __init__(self, cam, password, parent=None, every=SNAP_EVERY):
        super().__init__(parent); self.cam = dict(cam); self._pw = password; self.every = every
        self._stop = threading.Event(); self._th = None; self.errors = 0

    def start(self):
        self._stop.clear()
        self._th = threading.Thread(target=self._loop, name="cam-snap", daemon=True); self._th.start()

    def _loop(self):
        stop = self._stop
        while not stop.is_set():
            t0 = time.monotonic()
            data, err = C.fetch_snapshot(self.cam, self._pw, timeout=4.0)
            if stop.is_set():
                break
            try:                                                    # النافذة ممكن تكون انسكّرت بنفس اللحظة
                if data:
                    img = QImage.fromData(data)
                    if not img.isNull():
                        self.errors = 0; self.frame.emit(img)
                    del data
                else:
                    self.errors += 1
                    if C.auth_failed(err):                          # 401: وقف فوراً بلا إعادة (قفل الكاميرا بعد محاولات غلط)
                        self.failed.emit(err); stop.set(); break
                    if self.errors in (1, 5):
                        self.failed.emit(err or "HTTP")
            except RuntimeError:
                break
            stop.wait(max(0.05, self.every - (time.monotonic() - t0)))

    def stop(self):
        self._stop.set(); self._th = None; self._pw = None

    @property
    def active(self):
        return self._th is not None


# ---------------------------------------------------------------- لوحة الصورة
class CamView(QWidget):
    """بترسم آخر إطار (بالذاكرة) + الوقت فوق والاسم تحت. الإطار ما بينكتب على القرص إلا بـ «تصوير»."""
    def __init__(self):
        super().__init__(); self.img = None; self.name = ""; self.msg = ""; self.setMinimumSize(320, 180)
        self.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Expanding)
        self._clock = QTimer(self); self._clock.timeout.connect(self.update); self._clock.start(1000)

    def set_frame(self, img):
        self.img = img; self.msg = ""; self.update()

    def clear(self, msg=""):
        self.img = None; self.msg = msg; self.update()

    def paintEvent(self, _):
        p = QPainter(self); p.setRenderHint(QPainter.Antialiasing); p.setRenderHint(QPainter.SmoothPixmapTransform)
        r = QRectF(self.rect()); path = QPainterPath(); path.addRoundedRect(r, 16, 16); p.setClipPath(path)
        p.fillRect(r, QColor("#0A1022"))
        if self.img is not None and not self.img.isNull():
            sz = self.img.size().scaled(self.size(), Qt.KeepAspectRatio)
            tr = QRectF((r.width() - sz.width()) / 2, (r.height() - sz.height()) / 2, sz.width(), sz.height())
            p.drawImage(tr, self.img)
        else:
            f = QFont(fonts.family()); f.setPixelSize(16); f.setBold(True); p.setFont(f); p.setPen(QColor("#9FB0D4"))
            p.drawText(r.adjusted(20, 0, -20, 0), Qt.AlignCenter | Qt.TextWordWrap, self.msg or T("جارٍ الاتصال بالكاميرا…"))
        f = QFont("Consolas"); f.setStyleHint(QFont.Monospace); f.setPixelSize(15); f.setBold(True); p.setFont(f)
        ts = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        p.setPen(QColor(0, 0, 0, 160)); p.drawText(QRectF(15, 11, 260, 24), Qt.AlignLeft | Qt.AlignVCenter, ts)
        p.setPen(QColor("#FFFFFF")); p.drawText(QRectF(14, 10, 260, 24), Qt.AlignLeft | Qt.AlignVCenter, ts)
        if self.name:
            f2 = QFont(fonts.family()); f2.setPixelSize(14); f2.setBold(True); p.setFont(f2)
            br = QRectF(14, r.height() - 36, r.width() - 28, 24)
            p.setPen(QColor(0, 0, 0, 170)); p.drawText(br.translated(1, 1), Qt.AlignRight | Qt.AlignVCenter, self.name)
            p.setPen(QColor("#FFFFFF")); p.drawText(br, Qt.AlignRight | Qt.AlignVCenter, self.name)
        p.end()


# ---------------------------------------------------------------- سطح المكتب (التصوير)
def desktop_dir():
    """سطح المكتب الحقيقي: على ويندوز من SHGetKnownFolderPath (بيشتغل مع سطح مكتب OneDrive)، وإلا QStandardPaths."""
    if sys.platform == "win32":
        try:
            import ctypes
            from ctypes import wintypes

            class GUID(ctypes.Structure):
                _fields_ = [("a", wintypes.DWORD), ("b", wintypes.WORD), ("c", wintypes.WORD), ("d", ctypes.c_ubyte * 8)]
            fid = GUID(0xB4BFCC3A, 0xDB2C, 0x424C, (ctypes.c_ubyte * 8)(0xB0, 0x29, 0x7F, 0xE9, 0x9A, 0x87, 0xC6, 0x41))   # FOLDERID_Desktop
            out = ctypes.c_wchar_p()
            if ctypes.windll.shell32.SHGetKnownFolderPath(ctypes.byref(fid), 0, None, ctypes.byref(out)) == 0:
                path = out.value
                ctypes.windll.ole32.CoTaskMemFree(out)
                if path and os.path.isdir(path):
                    return path
        except Exception:
            pass
    from PySide6.QtCore import QStandardPaths
    p = QStandardPaths.writableLocation(QStandardPaths.DesktopLocation)
    if p and os.path.isdir(p):
        return p
    p = os.path.join(os.path.expanduser("~"), "Desktop")
    return p if os.path.isdir(p) else os.path.expanduser("~")


def save_shot(img, dept, camera, folder=None, when=None):
    """يحفظ الإطار PNG ويرجع المسار (أو "" إذا ما في إطار)."""
    if img is None or img.isNull():
        return ""
    folder = folder or desktop_dir()
    name = C.shot_name(dept, camera, when); path = os.path.join(folder, name); n = 2
    while os.path.exists(path):
        path = os.path.join(folder, name[:-4] + "_%d.png" % n); n += 1
    return path if img.save(path, "PNG") else ""


# ---------------------------------------------------------------- النافذة
QSS = """
QWidget#camlive { background: %(navy)s; }
QLabel { color: #E2E8F0; background: transparent; }
QLabel#ctitle { color: #FFFFFF; font-size: 21px; font-weight: 900; }
QLabel#csub { color: #AEB6D3; font-size: 12px; font-weight: 700; }
QLabel#clive { color: #FECACA; background: rgba(239,68,68,.16); border: 1px solid rgba(239,68,68,.55); border-radius: 13px; padding: 3px 12px; font-weight: 900; }
QPushButton#cwin { background: rgba(255,255,255,.06); border: 1px solid rgba(255,255,255,.16); border-radius: 10px; min-width: 38px; min-height: 36px; max-width: 38px; }
QPushButton#cwin:hover { background: rgba(255,255,255,.14); }
QPushButton#cclose { background: rgba(239,68,68,.14); border: 1px solid rgba(239,68,68,.55); border-radius: 10px; min-width: 38px; min-height: 36px; max-width: 38px; }
QPushButton#ctab { color: #E2E8F0; background: rgba(255,255,255,.05); border: 1px solid rgba(255,255,255,.16); border-radius: 14px; padding: 6px 16px; font-weight: 800; font-size: 14px; }
QPushButton#ctab:checked { color: %(navy)s; background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #F3D98B,stop:1 #D6A93E); border-color: #E9C46A; }
QLabel#chip { color: #CBD5E1; background: rgba(255,255,255,.04); border: 1px solid rgba(255,255,255,.16); border-radius: 14px; padding: 6px 12px; font-weight: 700; font-size: 12px; }
QLabel#chipok { color: #86EFAC; background: rgba(34,197,94,.08); border: 1px solid rgba(34,197,94,.55); border-radius: 14px; padding: 6px 12px; font-weight: 800; font-size: 12px; }
QPushButton#cq { color: #E2E8F0; background: transparent; border: none; padding: 6px 14px; font-weight: 800; }
QPushButton#cq:checked { color: %(navy)s; background: #E9C46A; border-radius: 11px; }
QFrame#cqbox { border: 1px solid rgba(255,255,255,.18); border-radius: 13px; }
QPushButton#cshot { color: %(navy)s; background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #F3D98B,stop:1 #D6A93E); border: none; border-radius: 13px; padding: 7px 16px; font-weight: 900; }
QFrame#ctoast { background: #0F1F45; border: 1px solid #E9C46A; border-radius: 14px; }
QPushButton#ctoastbtn { color: %(navy)s; background: #E9C46A; border: none; border-radius: 10px; padding: 5px 12px; font-weight: 900; }
""" % {"navy": NAVY}


def _icon(name, color="#E2E8F0", size=18):
    from PySide6.QtGui import QIcon
    return QIcon(design2.pix(name, size, color))


class LiveWindow(QWidget):
    """نافذة بث قسم: تبويب لكل كاميرا، ✕ — ملء الشاشة، الجودة خفيفة/عالية، تصوير. بيوقف البث بالإغلاق/التصغير."""
    closed = Signal()

    def __init__(self, repo, user, dept, cams, secrets, parent=None):
        super().__init__(parent, Qt.Window)
        self.repo, self.user, self.dept = repo, user, dict(dept or {})
        self.cams = list(cams); self._pw = dict(secrets or {}); self.cur = None; self.src = None; self.mode = ""
        self.quality = "sub"; self._logged = set()
        self.setObjectName("camlive"); self.setAttribute(Qt.WA_DeleteOnClose, True); self.setAttribute(Qt.WA_StyledBackground, True)
        self.setProperty("royal_fixed", True); self.setStyleSheet(QSS)
        self.setWindowTitle("AUREX HR PRO · %s · %s" % (self.dept.get("name", ""), T("مباشر")))
        try:
            from .. import i18n
            self.setLayoutDirection(Qt.LeftToRight if i18n.get_lang() == "en" else Qt.RightToLeft)
        except Exception:
            pass
        v = QVBoxLayout(self); v.setContentsMargins(22, 18, 22, 16); v.setSpacing(12)
        # ---- الرأس
        h = QHBoxLayout(); h.setSpacing(12)
        tile = QLabel(); tile.setFixedSize(52, 52); tile.setAlignment(Qt.AlignCenter)
        tile.setStyleSheet("background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #F3D98B,stop:1 #C9973A);border-radius:14px")
        tile.setPixmap(design2.pix("camera", 28, NAVY, 2.0)); h.addWidget(tile)
        tv = QVBoxLayout(); tv.setSpacing(0)
        self.title = QLabel("%s · %s" % (self.dept.get("name", ""), T("مباشر"))); self.title.setObjectName("ctitle")
        self.sub = QLabel(""); self.sub.setObjectName("csub"); tv.addWidget(self.title); tv.addWidget(self.sub); h.addLayout(tv)
        self.live = QLabel("● " + T("مباشر")); self.live.setObjectName("clive"); h.addWidget(self.live); h.addStretch()
        self.b_full = QPushButton(); self.b_full.setObjectName("cwin"); self.b_full.setIcon(_icon("expand")); self.b_full.setToolTip(T("ملء الشاشة"))
        self.b_min = QPushButton(); self.b_min.setObjectName("cwin"); self.b_min.setIcon(_icon("minus")); self.b_min.setToolTip(T("تصغير"))
        self.b_close = QPushButton(); self.b_close.setObjectName("cclose"); self.b_close.setIcon(_icon("x", "#FCA5A5")); self.b_close.setToolTip(T("إغلاق: يوقف البث فوراً"))
        for b in (self.b_full, self.b_min, self.b_close):
            b.setCursor(Qt.PointingHandCursor); b.setIconSize(QSize(18, 18)); h.addWidget(b)
        self.b_full.clicked.connect(self.toggle_full); self.b_min.clicked.connect(self.showMinimized); self.b_close.clicked.connect(self.close)
        v.addLayout(h)
        # ---- تبويبات الكاميرات
        th = QHBoxLayout(); th.setSpacing(8); self.tabs = {}
        for c in self.cams:
            b = QPushButton(c["name"]); b.setObjectName("ctab"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.setIcon(self._dot(c)); b.clicked.connect(lambda _=False, cid=c["id"]: self.show_cam(cid)); th.addWidget(b); self.tabs[c["id"]] = b
        th.addStretch(); v.addLayout(th)
        # ---- الصورة
        self.view = CamView(); v.addWidget(self.view, 1)
        # ---- الشريط السفلي
        fb = QHBoxLayout(); fb.setSpacing(8)
        ok = QLabel("● " + T("دون تسجيل أو حفظ")); ok.setObjectName("chipok"); fb.addWidget(ok)
        self.res = QLabel(""); self.res.setObjectName("chip"); fb.addWidget(self.res)
        st = QLabel(T("يتوقف البث فور الإغلاق")); st.setObjectName("chip"); fb.addWidget(st)
        fb.addStretch()
        self.shot_btn = QPushButton(T("تصوير")); self.shot_btn.setObjectName("cshot"); self.shot_btn.setIcon(_icon("shot", NAVY)); self.shot_btn.setCursor(Qt.PointingHandCursor)
        self.shot_btn.setToolTip(T("يحفظ الصورة الحالية على سطح المكتب، وهي الشيء الوحيد الذي يُحفظ")); self.shot_btn.clicked.connect(self.screenshot)
        fb.addWidget(self.shot_btn)
        ql = QLabel(T("الجودة")); ql.setStyleSheet("color:#94A3B8;font-weight:700"); fb.addWidget(ql)
        qb = QFrame(); qb.setObjectName("cqbox"); qh = QHBoxLayout(qb); qh.setContentsMargins(2, 2, 2, 2); qh.setSpacing(0); self.qbtn = {}
        for k, t in (("sub", "خفيفة"), ("main", "عالية")):
            b = QPushButton(T(t)); b.setObjectName("cq"); b.setCheckable(True); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda _=False, k=k: self.set_quality(k)); qh.addWidget(b); self.qbtn[k] = b
        fb.addWidget(qb); v.addLayout(fb)
        self.toast = None
        self._hide_timer = QTimer(self); self._hide_timer.setSingleShot(True); self._hide_timer.timeout.connect(self._idle_stop)
        self._stopped_idle = False
        from .pages import fit_window
        fit_window(self, 1240, 760, margin=60, min_w=0, min_h=0, cap_max=False)
        first = self.cams[0] if self.cams else None
        if first is not None:
            self.quality = first.get("quality") if first.get("quality") in C.QUALITIES else "sub"
            self.cur = first["id"]
        self._mark()

    # ---------------------------------------------------------- مساعدات
    @staticmethod
    def _dot(c):
        from PySide6.QtGui import QIcon, QPixmap
        ok = (C._PROBE.get(c["id"]) or (0, None))[1]
        pm = QPixmap(20, 20); pm.fill(Qt.transparent); p = QPainter(pm); p.setRenderHint(QPainter.Antialiasing); p.setPen(Qt.NoPen)
        p.setBrush(QColor("#22C55E" if ok else ("#94A3B8" if ok is False else "#E9C46A"))); p.drawEllipse(QRectF(5, 5, 10, 10)); p.end()
        return QIcon(pm)

    def cam(self, cid=None):
        cid = self.cur if cid is None else cid
        return next((c for c in self.cams if c["id"] == cid), None)

    def _mark(self):
        for k, b in self.tabs.items():
            b.setChecked(k == self.cur)
        for k, b in self.qbtn.items():
            b.setChecked(k == self.quality)
        c = self.cam()
        n, t = self.dept.get("now"), self.dept.get("total")
        parts = []
        if n is not None and t:
            parts.append(T("%d مداوم من %d") % (n, t))
        if c is not None:
            parts.append(T("كاميرا") + " " + C.BRAND_LABELS.get(c.get("brand"), "") + ((" " + c["model"]) if c.get("model") else ""))
        self.sub.setText(" · ".join(parts))
        self.view.name = c["name"] if c else ""
        self.res.setText(T("جودة خفيفة") if self.quality == "sub" else T("جودة عالية"))

    # ---------------------------------------------------------- تشغيل/إيقاف
    def showEvent(self, e):
        super().showEvent(e)
        if self.src is None and not self.isMinimized() and not self._stopped_idle:
            QTimer.singleShot(0, self.start)

    def start(self):
        """يبلّش البث للكاميرا الظاهرة (مشغّل واحد بس للنافذة)."""
        self.stop()
        c = self.cam()
        if c is None:
            self.view.clear(T("لا توجد كاميرات مفعّلة لهذا القسم")); return
        self._stopped_idle = False
        if c["id"] not in self._logged:                                  # سجل التدقيق: مين فتح أي كاميرا وإمتى
            self._logged.add(c["id"])
            try:
                C.log_open(self.repo, self.user, c, self.dept.get("name", ""))
            except Exception:
                pass
        pw = self._pw.get(c["id"], "")
        left = C.auth_blocked(c, pw)
        if left:                                                         # 100.43.0: انرفضت قبل شوي — ما منجرّب (قفل الكاميرا)
            self.mode = ""; self.view.clear(T(C.AUTH_HELD) % max(1, (left + 59) // 60)); return
        url = C.rtsp_url(c, self.quality, pw)
        self.view.clear(T("جارٍ الاتصال بالكاميرا…"))
        if url and not FORCE_SNAPSHOT and multimedia_ok():
            self.mode = "rtsp"; self.src = RtspSource(url, self)
            self.src.frame.connect(self._frame); self.src.failed.connect(self._rtsp_failed)
            try:
                self.src.start(); return
            except Exception as ex:
                self.src.stop(); self.src = None; self._rtsp_failed(str(ex))
                return
        self._fallback()

    def _fallback(self, why=""):
        c = self.cam()
        if c is None:
            return
        self.stop()
        if not C.snapshot_url(c):
            self.mode = ""
            self.view.clear(T("تعذّر تشغيل البث") + ((" — " + C.redact(why)) if why else "") + "\n" + T("ولا يوجد لهذه الكاميرا مسار صورة (snapshot) بديل."))
            return
        self.mode = "snapshot"; self.src = SnapshotSource(c, self._pw.get(c["id"], ""), self)
        self.src.frame.connect(self._frame); self.src.failed.connect(lambda m: self.view.clear(T("تعذّر جلب الصورة") + " — " + C.redact(m)) if self.view.img is None else None)
        self.src.start()

    def _rtsp_failed(self, why):
        if self.mode != "rtsp":
            return
        if C.auth_failed(why):                                       # 401: ولا محاولة زيادة (الكاميرا بتقفل العنوان)
            c = self.cam()
            if c is not None:
                C.mark_bad_auth(c, self._pw.get(c["id"], ""))
            self.stop(); self.view.clear(T("اسم المستخدم أو كلمة المرور غير صحيحة. صحّحهما من صفحة الكاميرات.")); return
        self._fallback(why)

    def _frame(self, img):
        if self.src is None:
            return
        self.view.set_frame(img)
        self.res.setText("%s · \u2066%d×%d\u2069" % (T("جودة خفيفة") if self.quality == "sub" else T("جودة عالية"), img.width(), img.height())
                         + (" · " + T("صور متتالية") if self.mode == "snapshot" else ""))

    def stop(self):
        """يوقف البث ويحرّر المشغّل فوراً."""
        s, self.src = self.src, None
        if s is not None:
            try:
                s.frame.disconnect()
            except Exception:
                pass
            s.stop(); s.deleteLater()
        self.mode = ""

    def _idle_stop(self):
        if self.isMinimized():
            self.stop(); self._stopped_idle = True; self.view.clear(T("البث موقوف (النافذة مصغّرة)"))

    def changeEvent(self, e):
        from PySide6.QtCore import QEvent
        if e.type() == QEvent.WindowStateChange:
            if self.isMinimized():
                self._hide_timer.start(HIDDEN_STOP_MS)
            else:
                self._hide_timer.stop()
                if self.src is None and self.isVisible():
                    QTimer.singleShot(0, self.start)
        super().changeEvent(e)

    def closeEvent(self, e):
        self._hide_timer.stop(); self.stop(); self._pw.clear(); self.view.clear()
        if self in OPEN:
            OPEN.remove(self)
        self.closed.emit()
        super().closeEvent(e)

    # ---------------------------------------------------------- أزرار
    def show_cam(self, cid):
        if cid == self.cur and self.src is not None:
            self._mark(); return
        self.cur = cid; self._mark(); self.start()

    def set_quality(self, q):
        if q not in C.QUALITIES:
            return
        changed = q != self.quality
        self.quality = q; self._mark()
        if changed:
            self.start()

    def toggle_full(self):
        self.showNormal() if self.isFullScreen() else self.showFullScreen()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key_Escape and self.isFullScreen():
            self.showNormal(); return
        super().keyPressEvent(e)

    def screenshot(self):
        """الإطار الحالي → PNG على سطح المكتب + إشعار صغير فيه «فتح المجلد». بالسجل: اسم الملف بس."""
        c = self.cam(); img = self.view.img
        if c is None or img is None or img.isNull():
            return self._toast(T("لا توجد صورة بعد: انتظر حتى تظهر الصورة"), "")
        try:
            path = save_shot(img, self.dept.get("name", ""), c["name"])
        except Exception:
            path = ""
        if not path:
            return self._toast(T("تعذّر حفظ الصورة على سطح المكتب"), "")
        try:
            C.log_shot(self.repo, self.user, c, path)
        except Exception:
            pass
        self.last_shot = path
        self._toast(T("انحفظت على سطح المكتب: %s") % os.path.basename(path), os.path.dirname(path))
        return path

    def _toast(self, text, folder):
        if self.toast is not None:
            self.toast.deleteLater()
        t = self.toast = QFrame(self); t.setObjectName("ctoast")
        h = QHBoxLayout(t); h.setContentsMargins(14, 8, 10, 8); h.setSpacing(10)
        lb = QLabel(text); lb.setStyleSheet("color:#F8FAFC;font-weight:800"); h.addWidget(lb)
        if folder:
            b = QPushButton(T("فتح المجلد")); b.setObjectName("ctoastbtn"); b.setCursor(Qt.PointingHandCursor)
            b.clicked.connect(lambda: self._open_folder(folder)); h.addWidget(b)
        t.adjustSize(); t.move((self.width() - t.width()) // 2, self.height() - t.height() - 70); t.show(); t.raise_()
        QTimer.singleShot(7000, lambda: t.hide() if self.toast is t else None)

    @staticmethod
    def _open_folder(folder):
        from PySide6.QtGui import QDesktopServices
        QDesktopServices.openUrl(QUrl.fromLocalFile(folder))


# ---------------------------------------------------------------- الفتح من «المداومون الآن»
def load_dept(repo, user, dept_id):
    """(بخيط خلفي) كاميرات القسم المسموحة + كلمات سرها (بالذاكرة بس). بيرفض من طبقة البيانات لمين ما إله صلاحية."""
    cams = C.visible(repo, user, dept_id)
    if not cams:
        raise C.CameraDenied("لا توجد كاميرات مفعّلة لهذا القسم أو ليس لديك صلاحية")
    C.probe(cams)
    return cams, {c["id"]: C.secret(repo, user, c["id"]) for c in cams}


def open_dept(win, repo, user, dept, done=None):
    """يفتح نافذة بث القسم (أو يرجّع المفتوحة لقدّام). الحد 4 نوافذ مع بعض."""
    from . import pages
    for w in OPEN:
        if w.dept.get("id") == dept.get("id"):
            w.showNormal(); w.raise_(); w.activateWindow()
            if done:
                done(w)
            return w
    if len(OPEN) >= C.MAX_VIEWS:
        pages.say(win, T("توجد %d نوافذ كاميرات مفتوحة. أغلق إحداها قبل فتح نافذة جديدة للحفاظ على أداء الجهاز.") % C.MAX_VIEWS, True, T("الكاميرات"))
        if done:
            done(None)
        return None

    def ready(res, err):
        if err or not res:
            pages.say(win, T(str(err)) if err else T("لا توجد كاميرات"), True, T("الكاميرات"))
            if done:
                done(None)
            return
        if len(OPEN) >= C.MAX_VIEWS:
            pages.say(win, T("توجد %d نوافذ كاميرات مفتوحة. أغلق إحداها قبل فتح نافذة جديدة للحفاظ على أداء الجهاز.") % C.MAX_VIEWS, True, T("الكاميرات"))
            if done:
                done(None)
            return
        cams, secrets = res
        w = LiveWindow(repo, user, dept, cams, secrets)
        OPEN.append(w); w.show(); w.raise_()
        if done:
            done(w)
    pages.run_bg(win, lambda: load_dept(repo, user, dept.get("id")), ready)
