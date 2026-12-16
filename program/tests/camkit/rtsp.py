"""Fake RTSP camera: a small pure-Python RTSP server (RTP/H.264 over TCP interleaved) fed by an ``ffmpeg``
test-pattern encoder. Only needs the ``ffmpeg`` binary (with libx264). No mediamtx required.

    srv = FakeRtsp(streams={"/Streaming/Channels/101": (1280, 720, 15),
                            "/Streaming/Channels/102": (640, 360, 10)}).start()
    srv.url("/Streaming/Channels/102")   -> rtsp://admin:Admin12345@127.0.0.1:<port>/Streaming/Channels/102
    srv.stop()

Supported: OPTIONS, DESCRIBE (SDP with sprop-parameter-sets), SETUP (TCP interleaved only; UDP gets
461 Unsupported Transport, which FFmpeg-based clients answer by retrying over TCP), PLAY, TEARDOWN,
GET_PARAMETER/SET_PARAMETER (keep-alive). Digest (default), Basic or no auth. Path match is case-insensitive
and the query string counts (so Dahua's /cam/realmonitor?channel=1&subtype=1 can be its own stream).
"""
import base64
import os
import random
import shutil
import socket
import struct
import subprocess
import threading
import time
import queue
from urllib.parse import urlsplit

from .digest import Authenticator

DEFAULT_STREAMS = {
    "/Streaming/Channels/101": (1280, 720, 15),
    "/Streaming/Channels/102": (640, 360, 10),
    "/cam/realmonitor?channel=1&subtype=0": (1280, 720, 15),
    "/cam/realmonitor?channel=1&subtype=1": (640, 360, 10),
}


def ffmpeg_path():
    return os.environ.get("CAMKIT_FFMPEG") or shutil.which("ffmpeg")


def rtsp_available():
    """(ok, reason). True when ffmpeg with libx264 is present."""
    ff = ffmpeg_path()
    if not ff:
        return False, "ffmpeg not found on PATH (set CAMKIT_FFMPEG to its full path)"
    try:
        out = subprocess.run([ff, "-hide_banner", "-encoders"], capture_output=True, text=True, timeout=20).stdout
    except Exception as e:  # pragma: no cover
        return False, "ffmpeg failed: %s" % e
    if "libx264" not in out:
        return False, "ffmpeg has no libx264 encoder"
    return True, ff


def _split_nals(buf):
    """Split Annex-B bytes into (complete NAL list, remaining tail)."""
    starts = []
    i = 0
    n = len(buf)
    while True:
        j = buf.find(b"\x00\x00\x01", i)
        if j < 0:
            break
        starts.append(j + 3)
        i = j + 3
    if not starts:
        return [], buf
    nals = []
    for a, b in zip(starts, starts[1:]):
        nals.append(buf[a:b - 3].rstrip(b"\x00"))
    return [x for x in nals if x], buf[starts[-1] - 3:] if n else b""


class H264Source:
    """One ffmpeg process -> access units (list of NAL bytes) broadcast to subscriber queues."""

    def __init__(self, label, width, height, fps, bitrate="600k"):
        self.label, self.w, self.h, self.fps, self.bitrate = label, width, height, fps, bitrate
        self.sps = self.pps = None
        self.ready = threading.Event()
        self._subs = set()
        self._lock = threading.Lock()
        self._proc = None
        self._stop = threading.Event()
        self.frames = 0
        self.error = ""

    def _cmd(self, overlay):
        ff = ffmpeg_path()
        cmd = [ff, "-hide_banner", "-loglevel", "error", "-nostdin", "-re", "-f", "lavfi", "-i",
               "testsrc2=size=%dx%d:rate=%d" % (self.w, self.h, self.fps)]
        if overlay:
            safe = "".join(c for c in self.label if c.isalnum() or c in " -_./") or "camkit"
            fs = max(14, self.h // 14)
            cmd += ["-vf", "drawtext=text='%s':fontsize=%d:x=10:y=10:fontcolor=white:box=1:boxcolor=black@0.6,"
                           "drawtext=text='%%{localtime}':fontsize=%d:x=10:y=%d:fontcolor=white:box=1:"
                           "boxcolor=black@0.6" % (safe, fs, fs, fs * 2)]
        cmd += ["-c:v", "libx264", "-preset", "ultrafast", "-tune", "zerolatency", "-profile:v", "baseline",
                "-pix_fmt", "yuv420p", "-g", str(self.fps), "-bf", "0", "-b:v", self.bitrate,
                "-x264-params", "aud=1:repeat-headers=1", "-f", "h264", "pipe:1"]
        return cmd

    def start(self, timeout=15):
        for overlay in (True, False):            # drawtext may lack a font (e.g. Windows) -> plain pattern
            self._stop.clear()
            self._proc = subprocess.Popen(self._cmd(overlay), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                                          bufsize=0)
            t = threading.Thread(target=self._reader, name="camkit-h264-%s" % self.label, daemon=True)
            t.start()
            if self.ready.wait(timeout):
                return self
            self._kill()
            try:
                self.error = self._proc.stderr.read().decode("utf-8", "replace")[-500:]
            except Exception:
                pass
        raise RuntimeError("ffmpeg did not produce H.264 for %s: %s" % (self.label, self.error))

    def _reader(self):
        proc, buf, au = self._proc, b"", []
        out = proc.stdout
        while not self._stop.is_set():
            chunk = out.read(65536)
            if not chunk:
                break
            buf += chunk
            nals, buf = _split_nals(buf)
            for nal in nals:
                t = nal[0] & 0x1F
                if t == 9:                        # access unit delimiter -> previous AU complete
                    if au:
                        self._emit(au)
                    au = []
                    continue
                if t == 7:
                    self.sps = nal
                elif t == 8:
                    self.pps = nal
                au.append(nal)

    def _emit(self, au):
        self.frames += 1
        if self.sps and self.pps:
            self.ready.set()
        key = any((n[0] & 0x1F) == 5 for n in au)
        ts = int(time.monotonic() * 90000) & 0xFFFFFFFF
        with self._lock:
            subs = list(self._subs)
        for q in subs:
            try:
                q.put_nowait((ts, key, au))
            except queue.Full:
                pass

    def subscribe(self):
        q = queue.Queue(maxsize=self.fps * 4)
        with self._lock:
            self._subs.add(q)
        return q

    def unsubscribe(self, q):
        with self._lock:
            self._subs.discard(q)

    def _kill(self):
        self._stop.set()
        p = self._proc
        if p and p.poll() is None:
            p.kill()
            try:
                p.wait(5)
            except Exception:
                pass

    def stop(self):
        self._kill()

    def sdp_fmtp(self):
        return ("packetization-mode=1;profile-level-id=%s;sprop-parameter-sets=%s,%s"
                % (self.sps[1:4].hex().upper(), base64.b64encode(self.sps).decode(),
                   base64.b64encode(self.pps).decode()))


def _rtp_packets(au, ts, seq, ssrc, mtu=1400):
    """Yield (seq, packet) for one access unit (RFC 6184 single NAL / FU-A)."""
    nals = [n for n in au if (n[0] & 0x1F) != 9]
    for i, nal in enumerate(nals):
        last_nal = i == len(nals) - 1
        if len(nal) <= mtu:
            frags = [(nal, True)]
        else:
            hdr, payload = nal[0], nal[1:]
            ind = (hdr & 0xE0) | 28
            typ = hdr & 0x1F
            frags = []
            pos = 0
            while pos < len(payload):
                part = payload[pos:pos + mtu - 2]
                s = 0x80 if pos == 0 else 0
                pos += len(part)
                e = 0x40 if pos >= len(payload) else 0
                frags.append((bytes([ind, s | e | typ]) + part, bool(e)))
        for data, end in frags:
            marker = 0x80 if (last_nal and end) else 0
            pkt = struct.pack("!BBHII", 0x80, marker | 96, seq & 0xFFFF, ts, ssrc) + data
            yield pkt
            seq += 1


class _Session:
    def __init__(self, conn, srv):
        self.conn, self.srv = conn, srv
        self.id = "%08X" % random.getrandbits(32)
        self.stream_key = None
        self.playing = False
        self.send_lock = threading.Lock()
        self.stop = threading.Event()
        self.seq = random.getrandbits(16)
        self.ssrc = random.getrandbits(32)
        self.packets = 0

    def send(self, data):
        with self.send_lock:
            self.conn.sendall(data)

    def play_loop(self, src):
        q = src.subscribe()
        try:
            started = False
            while not self.stop.is_set() and not self.srv._stop.is_set():
                try:
                    ts, key, au = q.get(timeout=0.5)
                except queue.Empty:
                    continue
                if not started:
                    if not key:
                        continue
                    started = True
                    if not any((n[0] & 0x1F) == 7 for n in au):
                        au = [src.sps, src.pps] + au
                out = []
                for pkt in _rtp_packets(au, ts, self.seq, self.ssrc):
                    out.append(b"$\x00" + struct.pack("!H", len(pkt)) + pkt)
                    self.seq = (self.seq + 1) & 0xFFFF
                    self.packets += 1
                self.send(b"".join(out))
        except OSError:
            pass
        finally:
            src.unsubscribe(q)
            self.stop.set()


class FakeRtsp:
    def __init__(self, host="127.0.0.1", port=0, user="admin", password="Admin12345", auth="digest",
                 streams=None, name="CAMKIT-RTSP", realm="IP Camera"):
        self.host, self._want_port = host, port
        self.user, self.password, self.name = user, password, name
        self.auth = Authenticator(realm, user, password, mode=auth)
        self.streams = dict(streams or DEFAULT_STREAMS)
        self.sources = {}
        self._keys = {}
        self._sock = None
        self._stop = threading.Event()
        self.sessions = []
        self.requests = []

    @staticmethod
    def _norm(path_query):
        return path_query.rstrip("/").lower()

    def start(self):
        ok, why = rtsp_available()
        if not ok:
            raise RuntimeError(why)
        try:
            for key, (w, h, fps) in self.streams.items():
                label = "%s %s" % (self.name, key)
                src = H264Source(label, w, h, fps)
                self.sources[key] = src.start()
                self._keys[self._norm(key)] = key
            self._sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
            self._sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            self._sock.bind((self.host, self._want_port))
            self._sock.listen(16)
            self._sock.settimeout(0.2)
        except Exception:
            self.stop()
            raise
        self._stop.clear()
        threading.Thread(target=self._accept_loop, name="camkit-rtsp-accept", daemon=True).start()
        return self

    def stop(self):
        self._stop.set()
        for s in list(self.sessions):
            s.stop.set()
            try:
                s.conn.close()
            except OSError:
                pass
        if self._sock is not None:
            try:
                self._sock.close()
            except OSError:
                pass
            self._sock = None
        for src in self.sources.values():
            src.stop()
        self.sources.clear()

    def __enter__(self):
        return self.start() if self._sock is None else self

    def __exit__(self, *exc):
        self.stop()

    @property
    def port(self):
        return self._sock.getsockname()[1] if self._sock else self._want_port

    def url(self, path, with_credentials=True):
        cred = "%s:%s@" % (self.user, self.password) if with_credentials and self.auth.mode != "none" else ""
        return "rtsp://%s%s:%d%s" % (cred, self.host, self.port, path)

    def info(self):
        return {"brand": "rtsp", "name": self.name, "ip": self.host, "port": self.port, "user": self.user,
                "password": self.password, "auth": self.auth.mode,
                "urls": {k: self.url(k) for k in self.streams},
                "urls_no_auth": {k: self.url(k, False) for k in self.streams}, "server": self}

    # ---- protocol --------------------------------------------------------------------------------------------
    def _accept_loop(self):
        while not self._stop.is_set():
            try:
                conn, _ = self._sock.accept()
            except socket.timeout:
                continue
            except OSError:
                break
            conn.settimeout(None)
            conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
            threading.Thread(target=self._client, args=(conn,), daemon=True).start()

    def _find(self, url):
        for suffix in ("/trackid=1", "/trackid=0", "/track1"):
            if url.lower().endswith(suffix):
                url = url[: -len(suffix)]
        u = urlsplit(url)
        path = u.path
        key = path + ("?" + u.query if u.query else "")
        return self._keys.get(self._norm(key)) or self._keys.get(self._norm(path))

    def _client(self, conn):
        sess = _Session(conn, self)
        self.sessions.append(sess)
        f = conn.makefile("rb")
        try:
            while not self._stop.is_set():
                first = f.read(1)
                if not first:
                    break
                if first == b"$":                         # interleaved RTCP from client: skip
                    hdr = f.read(3)
                    if len(hdr) < 3:
                        break
                    f.read(struct.unpack("!H", hdr[1:])[0])
                    continue
                line = first + f.readline()
                if not line.strip():
                    continue
                headers = {}
                while True:
                    hl = f.readline()
                    if not hl or hl in (b"\r\n", b"\n"):
                        break
                    k, _, v = hl.decode("utf-8", "replace").partition(":")
                    headers[k.strip().lower()] = v.strip()
                n = int(headers.get("content-length", "0") or 0)
                if n:
                    f.read(n)
                parts = line.decode("utf-8", "replace").split()
                if len(parts) < 2:
                    break
                if not self._request(sess, parts[0].upper(), parts[1], headers):
                    break
        except OSError:
            pass
        finally:
            sess.stop.set()
            try:
                conn.close()
            except OSError:
                pass
            try:
                self.sessions.remove(sess)
            except ValueError:
                pass

    def _reply(self, sess, code, reason, cseq, headers=None, body=b""):
        h = ["RTSP/1.0 %d %s" % (code, reason), "CSeq: %s" % cseq, "Server: camkit"]
        for k, v in (headers or {}).items():
            h.append("%s: %s" % (k, v))
        if body:
            h.append("Content-Length: %d" % len(body))
        sess.send(("\r\n".join(h) + "\r\n\r\n").encode("utf-8") + body)

    def _request(self, sess, method, url, headers):
        cseq = headers.get("cseq", "0")
        self.requests.append((method, url))
        if method == "OPTIONS":
            self._reply(sess, 200, "OK", cseq,
                        {"Public": "OPTIONS, DESCRIBE, SETUP, PLAY, TEARDOWN, GET_PARAMETER, SET_PARAMETER"})
            return True
        if not self.auth.check(method, headers.get("authorization")):
            self._reply(sess, 401, "Unauthorized", cseq, {"WWW-Authenticate": self.auth.challenge()})
            return True
        if method in ("GET_PARAMETER", "SET_PARAMETER"):
            self._reply(sess, 200, "OK", cseq, {"Session": sess.id})
            return True
        if method == "TEARDOWN":
            self._reply(sess, 200, "OK", cseq, {"Session": sess.id})
            sess.stop.set()
            return False
        key = self._find(url)
        if key is None:
            self._reply(sess, 404, "Stream Not Found", cseq)
            return True
        src = self.sources[key]
        if method == "DESCRIBE":
            sdp = ("v=0\r\no=- %d 1 IN IP4 %s\r\ns=%s\r\nc=IN IP4 0.0.0.0\r\nt=0 0\r\na=control:*\r\n"
                   "a=range:npt=now-\r\nm=video 0 RTP/AVP 96\r\na=rtpmap:96 H264/90000\r\na=fmtp:96 %s\r\n"
                   "a=framerate:%d\r\na=control:trackID=1\r\n"
                   % (int(time.time()), self.host, self.name, src.sdp_fmtp(), src.fps)).encode()
            base = url if url.endswith("/") else url + "/"
            self._reply(sess, 200, "OK", cseq, {"Content-Base": base, "Content-Type": "application/sdp"}, sdp)
            return True
        if method == "SETUP":
            tr = headers.get("transport", "")
            if "TCP" not in tr.upper():
                self._reply(sess, 461, "Unsupported Transport", cseq)
                return True
            sess.stream_key = key
            self._reply(sess, 200, "OK", cseq, {"Transport": "RTP/AVP/TCP;unicast;interleaved=0-1;ssrc=%08X"
                                                % sess.ssrc, "Session": "%s;timeout=60" % sess.id})
            return True
        if method == "PLAY":
            if sess.stream_key is None:
                self._reply(sess, 455, "Method Not Valid in This State", cseq)
                return True
            self._reply(sess, 200, "OK", cseq, {"Session": sess.id, "Range": "npt=0.000-",
                                                "RTP-Info": "url=%s;seq=%d" % (url.rstrip("/") + "/trackID=1",
                                                                               sess.seq)})
            if not sess.playing:
                sess.playing = True
                threading.Thread(target=sess.play_loop, args=(self.sources[sess.stream_key],),
                                 daemon=True).start()
            return True
        self._reply(sess, 405, "Method Not Allowed", cseq)
        return True
