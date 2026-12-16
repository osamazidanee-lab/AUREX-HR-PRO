"""Headless check: can PySide6's QMediaPlayer (FFmpeg backend) play a URL and hand frames to a QVideoSink?

    QT_QPA_PLATFORM=offscreen python -m camkit.qt_probe rtsp://admin:Admin12345@127.0.0.1:8554/Streaming/Channels/102 \
        --frames 5 --timeout 20 --save /tmp/frame.png

Prints one JSON line: {"ok": bool, "frames": n, "size": [w, h], "error": "...", "backend": "...", "elapsed": s}.
Run it in a subprocess (as tests/test_camkit.py does) so a Qt crash cannot take down the test run."""
import argparse
import json
import os
import sys
import time


def probe(url, frames=5, timeout=20.0, save=None):
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    os.environ.setdefault("QT_MEDIA_BACKEND", "ffmpeg")
    from PySide6.QtCore import QTimer, QUrl
    from PySide6.QtGui import QGuiApplication
    from PySide6.QtMultimedia import QMediaPlayer, QVideoSink

    app = QGuiApplication.instance() or QGuiApplication(sys.argv[:1])
    res = {"ok": False, "frames": 0, "size": None, "error": "", "backend": os.environ.get("QT_MEDIA_BACKEND"),
           "url": url}
    player = QMediaPlayer()
    sink = QVideoSink()
    player.setVideoSink(sink)
    t0 = time.time()

    def on_frame(frame):
        if not frame.isValid():
            return
        res["frames"] += 1
        if res["frames"] == 1:
            img = frame.toImage()
            res["size"] = [img.width(), img.height()]
            if save:
                img.save(save)
        if res["frames"] >= frames:
            res["ok"] = True
            app.quit()

    def on_error(err, text=""):
        res["error"] = "%s %s" % (err, text or player.errorString())
        app.quit()

    sink.videoFrameChanged.connect(on_frame)
    player.errorOccurred.connect(on_error)
    QTimer.singleShot(int(timeout * 1000), app.quit)
    player.setSource(QUrl(url))
    player.play()
    app.exec()
    res["elapsed"] = round(time.time() - t0, 2)
    if not res["ok"] and not res["error"]:
        res["error"] = "timeout after %.0fs (mediaStatus=%s)" % (timeout, player.mediaStatus())
    player.stop()
    return res


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("url")
    ap.add_argument("--frames", type=int, default=5)
    ap.add_argument("--timeout", type=float, default=20.0)
    ap.add_argument("--save")
    a = ap.parse_args(argv)
    r = probe(a.url, a.frames, a.timeout, a.save)
    print(json.dumps(r))
    sys.stdout.flush()
    os._exit(0 if r["ok"] else 1)       # skip Qt teardown (it can crash on some platforms after a stream)


if __name__ == "__main__":
    main()
