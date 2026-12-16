"""Minimal RFC 2617/7616 (MD5) Digest + optional Basic authentication, shared by the HTTP and RTSP fakes."""
import base64
import hashlib
import os
import re
import threading
from collections import OrderedDict

_PARAM = re.compile(r'(\w+)\s*=\s*(?:"((?:[^"\\]|\\.)*)"|([^,\s]*))')


def _md5(s):
    return hashlib.md5(s.encode("utf-8")).hexdigest()


def parse_auth_params(value):
    """Parse 'k=v, k2="v2"' into a dict with lower-case keys."""
    return {k.lower(): (q if u == "" else u) for k, q, u in _PARAM.findall(value)}


class Authenticator:
    """mode: 'digest' | 'basic' | 'none' | 'digest+basic' (either accepted; challenge is Digest)."""

    def __init__(self, realm, user, password, mode="digest", qop=True):
        self.realm, self.user, self.password, self.mode, self.qop = realm, user, password, mode, qop
        self.opaque = os.urandom(8).hex()
        self._nonces = OrderedDict()
        self._lock = threading.Lock()

    def _new_nonce(self):
        n = os.urandom(16).hex()
        with self._lock:
            self._nonces[n] = True
            while len(self._nonces) > 512:
                self._nonces.popitem(last=False)
        return n

    def challenge(self):
        """Value for WWW-Authenticate."""
        if self.mode == "basic":
            return 'Basic realm="%s"' % self.realm
        parts = ['realm="%s"' % self.realm, 'nonce="%s"' % self._new_nonce(), 'opaque="%s"' % self.opaque,
                 "algorithm=MD5"]
        if self.qop:
            parts.insert(1, 'qop="auth"')
        return "Digest " + ", ".join(parts)

    def check(self, method, header):
        """True if the Authorization header value is valid for this method."""
        if self.mode == "none":
            return True
        if not header:
            return False
        scheme, _, rest = header.strip().partition(" ")
        scheme = scheme.lower()
        if scheme == "basic" and self.mode in ("basic", "digest+basic"):
            try:
                u, _, p = base64.b64decode(rest.strip()).decode("utf-8").partition(":")
            except Exception:
                return False
            return u == self.user and p == self.password
        if scheme != "digest" or self.mode == "basic":
            return False
        p = parse_auth_params(rest)
        if p.get("username") != self.user or p.get("realm") != self.realm:
            return False
        nonce = p.get("nonce", "")
        with self._lock:
            if nonce not in self._nonces:
                return False
        ha1 = _md5("%s:%s:%s" % (self.user, self.realm, self.password))
        ha2 = _md5("%s:%s" % (method, p.get("uri", "")))
        if p.get("qop"):
            expect = _md5(":".join([ha1, nonce, p.get("nc", ""), p.get("cnonce", ""), p["qop"], ha2]))
        else:
            expect = _md5("%s:%s:%s" % (ha1, nonce, ha2))
        return expect == p.get("response")
