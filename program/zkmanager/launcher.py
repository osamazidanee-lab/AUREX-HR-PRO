"""تشغيل مدير التراخيص كنافذة برنامج مستقلة (Edge/Chrome بوضع التطبيق) مع إنهاء تلقائي عند إغلاق النافذة."""
import os, socket, subprocess, sys, threading, time, traceback, urllib.request
from . import store

PORT = int(os.environ.get("ZKM_PORT", "5871"))


def _free(p):
    s = socket.socket()
    try:
        s.bind(("127.0.0.1", p))
        return True
    except OSError:
        return False
    finally:
        s.close()


def _ours(p):
    try:
        return urllib.request.urlopen("http://127.0.0.1:%d/api/id" % p, timeout=2).read() == b"ZKLicenseManager"
    except Exception:
        return False


def find_browser():
    pf = [os.environ.get("ProgramFiles(x86)", r"C:\Program Files (x86)"), os.environ.get("ProgramFiles", r"C:\Program Files"),
          os.environ.get("LOCALAPPDATA", "")]
    cands = [os.path.join(b, r"Microsoft\Edge\Application\msedge.exe") for b in pf] + \
            [os.path.join(b, r"Google\Chrome\Application\chrome.exe") for b in pf]
    for c in cands:
        if c and os.path.exists(c):
            return c
    for exe in ("microsoft-edge", "google-chrome", "chromium", "chromium-browser"):
        from shutil import which
        if which(exe):
            return which(exe)
    return None


def open_window(url):
    b = find_browser()
    if b:
        prof = os.path.join(store.DATA_DIR, "window")
        try:
            return subprocess.Popen([b, "--app=" + url, "--user-data-dir=" + prof, "--window-size=1280,860", "--no-first-run",
                                     "--no-default-browser-check", "--disable-sync", "--disable-translate"])
        except OSError:
            pass
    import webbrowser
    webbrowser.open(url)
    return None


def watchdog(state, vault):
    t0 = time.time()
    while True:
        time.sleep(1.5)
        now = time.time()
        gone = (state["seen"] and now - state["last_ping"] > 120) or (state["bye"] and now - state["bye"] > 5) or \
               (not state["seen"] and now - t0 > 90)
        if gone:
            vault.lock()
            os._exit(0)


def message(text):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, "مدير التراخيص", 0x10)
    except Exception:
        print(text)


def main():
    from .app import app, V, STATE
    port = PORT if _free(PORT) else 0
    if port == 0:
        if _ours(PORT):                     # نسخة تعمل: افتح نافذة لها فقط
            open_window("http://127.0.0.1:%d/" % PORT)
            return
        s = socket.socket(); s.bind(("127.0.0.1", 0)); port = s.getsockname()[1]; s.close()
    try:
        from waitress import serve
    except ImportError:
        serve = None
    if "--no-window" not in sys.argv:
        threading.Thread(target=lambda: (time.sleep(0.8), open_window("http://127.0.0.1:%d/" % port)), daemon=True).start()
    threading.Thread(target=watchdog, args=(STATE, V), daemon=True).start()
    if serve:
        serve(app, host="127.0.0.1", port=port, threads=4, ident="")
    else:
        app.run(host="127.0.0.1", port=port, threaded=True)


def run():
    try:
        main()
    except Exception:
        err = traceback.format_exc()
        try:
            open(os.path.join(store.DATA_DIR, "crash.log"), "a", encoding="utf-8").write(err + "\n")
        except Exception:
            pass
        message("تعذّر تشغيل مدير التراخيص:\n" + err[-600:])
        sys.exit(1)
