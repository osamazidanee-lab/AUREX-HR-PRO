"""Serve several fake IP cameras for manual testing of AUREX HR PRO's camera feature (no real cameras needed).

Examples (run from the program/ folder):
    python tools/fake_cameras.py                         # 1 Hikvision, 1 Dahua, 1 Provision, 1 MJPEG (+RTSP if ffmpeg)
    python tools/fake_cameras.py --hik 3 --dahua 2 --base-port 18080 --json cams.json
    python tools/fake_cameras.py --host 0.0.0.0 --base-port 18080    # reachable from other PCs on the LAN
    python tools/fake_cameras.py --distinct-ips --http-port 8080     # each camera on its own 127.0.0.x address
Stop with Ctrl+C. The kit itself lives in tests/camkit (see tests/camkit/README.md).
"""
import argparse
import itertools
import json
import os
import signal
import sys
import threading

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(os.path.dirname(HERE), "tests"))

from camkit import (DEFAULT_PASSWORD, DEFAULT_USER, FakeDahua, FakeHikvision, FakeMjpeg,  # noqa: E402
                    FakeProvision, FakeRtsp, rtsp_available)
from camkit.rtsp import DEFAULT_STREAMS  # noqa: E402


def build_parser():
    ap = argparse.ArgumentParser(description="Serve fake IP cameras (Hikvision / Dahua / Provision-ISR / MJPEG / "
                                             "RTSP) for manual testing.",
                                 formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    ap.add_argument("--hik", type=int, default=1, help="number of Hikvision ISAPI cameras (default 1)")
    ap.add_argument("--dahua", type=int, default=1, help="number of Dahua CGI cameras (default 1)")
    ap.add_argument("--provision", type=int, default=1, help="number of Provision-ISR cameras (default 1)")
    ap.add_argument("--mjpeg", type=int, default=1, help="number of generic MJPEG cameras (default 1)")
    ap.add_argument("--rtsp", choices=("auto", "on", "off"), default="auto",
                    help="RTSP server (needs ffmpeg with libx264). auto = start if available (default)")
    ap.add_argument("--host", default="127.0.0.1", help="bind address (0.0.0.0 = all interfaces)")
    ap.add_argument("--base-port", type=int, default=0,
                    help="first port; cameras get consecutive ports. 0 = random free ports (default)")
    ap.add_argument("--distinct-ips", action="store_true",
                    help="give every camera its own loopback IP 127.0.0.<10+i> on --http-port (like a real LAN)")
    ap.add_argument("--http-port", type=int, default=8080, help="port used with --distinct-ips (default 8080)")
    ap.add_argument("--rtsp-port", type=int, default=0, help="RTSP port (default: random; 8554 is common)")
    ap.add_argument("--user", default=DEFAULT_USER)
    ap.add_argument("--password", default=DEFAULT_PASSWORD)
    ap.add_argument("--channels", type=int, default=1, help="channels per HTTP camera (default 1)")
    ap.add_argument("--lockout", type=int, default=5,
                    help="lock a camera after N bad logins (0 = never; default 5)")
    ap.add_argument("--lockout-seconds", type=float, default=60.0, help="lock duration (default 60)")
    ap.add_argument("--auth", choices=("digest", "basic", "digest+basic", "none"), default=None,
                    help="force one auth mode for all HTTP cameras (default: brand default; MJPEG = none)")
    ap.add_argument("--provision-path", action="append", default=None,
                    help="Provision-ISR snapshot path (repeatable). Default: %s"
                         % ", ".join(FakeProvision.DEFAULT_SNAPSHOT_PATHS))
    ap.add_argument("--fps", type=float, default=5.0, help="MJPEG frames per second (default 5)")
    ap.add_argument("--json", metavar="FILE", help="also write the camera list as JSON to FILE")
    ap.add_argument("--verbose", action="store_true", help="log every HTTP request")
    return ap


def start_all(a):
    cams = []
    ports = itertools.count(a.base_port) if a.base_port else itertools.repeat(0)
    ips = (("127.0.0.%d" % (10 + i)) for i in itertools.count())
    common = dict(user=a.user, password=a.password, channels=a.channels, verbose=a.verbose,
                  lockout_after=a.lockout or None, lockout_seconds=a.lockout_seconds)
    if a.auth:
        common["auth"] = a.auth
    plan = [(FakeHikvision, "Hik", a.hik, {}), (FakeDahua, "Dahua", a.dahua, {}),
            (FakeProvision, "Provision", a.provision, {"snapshot_paths": a.provision_path}),
            (FakeMjpeg, "MJPEG", a.mjpeg, {"fps": a.fps})]
    for cls, label, n, extra in plan:
        for i in range(n):
            if a.distinct_ips:
                host, port = next(ips), a.http_port
            else:
                host, port = a.host, next(ports)
            cams.append(cls(name="%s-%d" % (label, i + 1), host=host, port=port, **common, **extra).start())
    rtsp = None
    if a.rtsp != "off":
        ok, why = rtsp_available()
        if ok:
            host = next(ips) if a.distinct_ips else a.host
            rtsp = FakeRtsp(host=host, port=a.rtsp_port, user=a.user, password=a.password, name="RTSP-1",
                            streams=DEFAULT_STREAMS).start()
        elif a.rtsp == "on":
            raise SystemExit("RTSP requested but unavailable: " + why)
        else:
            print("(RTSP skipped: %s)" % why)
    return cams, rtsp


def describe(cams, rtsp):
    out = []
    for c in cams:
        d = dict(c.info())
        d.pop("server")
        out.append(d)
    if rtsp:
        d = dict(rtsp.info())
        d.pop("server")
        out.append(d)
    return out


def main(argv=None):
    a = build_parser().parse_args(argv)
    cams, rtsp = start_all(a)
    info = describe(cams, rtsp)
    print("Fake cameras running (user=%s password=%s). Ctrl+C to stop.\n" % (a.user, a.password))
    for d in info:
        print("%-12s %-10s %s:%d  auth=%s" % (d["name"], d["brand"], d["ip"], d["port"], d["auth"]))
        for k, u in d["urls"].items():
            print("    %-40s %s" % (k, u))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(info, f, indent=2)
        print("\nJSON written to", a.json)
    sys.stdout.flush()
    done = threading.Event()
    signal.signal(signal.SIGINT, lambda *_: done.set())
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, lambda *_: done.set())
    try:
        while not done.wait(0.5):
            pass
    finally:
        for c in cams:
            c.stop()
        if rtsp:
            rtsp.stop()
        print("stopped.")


if __name__ == "__main__":
    main()
