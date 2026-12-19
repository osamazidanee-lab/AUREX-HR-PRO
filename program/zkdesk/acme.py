# -*- coding: utf-8 -*-
"""100.54.0: شهادة أمان موثوقة مجانية (Let's Encrypt) لرابط الآيفون، تلقائياً وبلا فتح بورت 80.

بروتوكول ACME v2 (RFC 8555) بتحدي DNS-01: البرنامج بيحط سطر TXT مؤقت على الاسم الثابت (DuckDNS) بيثبت إنه صاحب
الاسم، وLet's Encrypt بتصدر شهادة لـ 90 يوم، والبرنامج بيجدّدها لحاله قبل ما تخلص بشهر. بدون الشهادة هاي Safari بيطلّع
تحذير، والدخول بالوجه والإشعارات ما بيشتغلوا أصلاً (الآيفون بيطلب شهادة موثوقة لهم)."""
import json
import time
import urllib.error
import urllib.request

from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.x509.oid import NameOID

from .webauthn import b64u

LE = "https://acme-v02.api.letsencrypt.org/directory"
LE_STAGING = "https://acme-staging-v02.api.letsencrypt.org/directory"


class AcmeError(RuntimeError):
    pass


def new_key():
    return ec.generate_private_key(ec.SECP256R1())


def key_pem(k):
    return k.private_bytes(serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())


def load_key(pem):
    return serialization.load_pem_private_key(pem if isinstance(pem, bytes) else pem.encode("ascii"), None)


def jwk(k):
    n = k.public_key().public_numbers()
    return {"crv": "P-256", "kty": "EC", "x": b64u(n.x.to_bytes(32, "big")), "y": b64u(n.y.to_bytes(32, "big"))}


def thumbprint(k):
    h = hashes.Hash(hashes.SHA256()); h.update(json.dumps(jwk(k), sort_keys=True, separators=(",", ":")).encode()); return b64u(h.finalize())


def txt_value(token, k):
    h = hashes.Hash(hashes.SHA256()); h.update(("%s.%s" % (token, thumbprint(k))).encode()); return b64u(h.finalize())


def cert_expiry(pem):
    """تاريخ انتهاء الشهادة (datetime UTC) أو None."""
    try:
        c = x509.load_pem_x509_certificate(pem if isinstance(pem, bytes) else pem.encode("ascii"))
    except Exception:
        return None
    return getattr(c, "not_valid_after_utc", None) or c.not_valid_after


class Client:
    def __init__(self, account_key, directory=LE, opener=None, timeout=20, sleep=time.sleep):
        self.k, self.dir_url, self.timeout, self.sleep = account_key, directory, timeout, sleep
        self.op = opener or urllib.request.build_opener()
        self.d = None; self.kid = None; self.nonce = None

    def _req(self, url, data=None, method=None, headers=None):
        r = urllib.request.Request(url, data=data, method=method or ("POST" if data is not None else "GET"), headers=headers or {})
        try:
            resp = self.op.open(r, timeout=self.timeout)
            body, code, hdr = resp.read(), resp.status, resp.headers
        except urllib.error.HTTPError as e:
            body, code, hdr = e.read(), e.code, e.headers
        if hdr.get("Replay-Nonce"):
            self.nonce = hdr["Replay-Nonce"]
        return code, hdr, body

    def directory(self):
        if self.d is None:
            code, _, body = self._req(self.dir_url)
            if code != 200:
                raise AcmeError("تعذّر الاتصال بخدمة الشهادات (%s)" % code)
            self.d = json.loads(body)
        return self.d

    def _nonce(self):
        if not self.nonce:
            self._req(self.directory()["newNonce"], method="HEAD")
        n, self.nonce = self.nonce, None
        if not n:
            raise AcmeError("خدمة الشهادات لم ترد")
        return n

    def post(self, url, payload, retry=2):
        prot = {"alg": "ES256", "nonce": self._nonce(), "url": url}
        prot.update({"kid": self.kid} if self.kid else {"jwk": jwk(self.k)})
        p64 = b64u(json.dumps(prot).encode()); b64 = "" if payload is None else b64u(json.dumps(payload).encode())
        r, s = decode_dss_signature(self.k.sign(("%s.%s" % (p64, b64)).encode(), ec.ECDSA(hashes.SHA256())))
        body = json.dumps({"protected": p64, "payload": b64, "signature": b64u(r.to_bytes(32, "big") + s.to_bytes(32, "big"))}).encode()
        code, hdr, out = self._req(url, body, headers={"Content-Type": "application/jose+json"})
        if code == 400 and retry and b"badNonce" in out:
            return self.post(url, payload, retry - 1)
        if code >= 400:
            try:
                detail = json.loads(out).get("detail", "")
            except ValueError:
                detail = out[:200].decode("utf-8", "replace")
            raise AcmeError("خدمة الشهادات رفضت الطلب: %s" % detail)
        return code, hdr, out

    def account(self):
        _, hdr, _ = self.post(self.directory()["newAccount"], {"termsOfServiceAgreed": True})
        self.kid = hdr["Location"]
        return self.kid

    def _poll(self, url, done=("valid",), bad=("invalid",), tries=40, wait=3):
        for _ in range(tries):
            _, _, out = self.post(url, None); o = json.loads(out)
            if o.get("status") in done:
                return o
            if o.get("status") in bad:
                err = o.get("error") or next((c.get("error") for c in o.get("challenges", []) if c.get("error")), {}) or {}
                raise AcmeError("تعذّر التحقق من الاسم: %s" % (err.get("detail") or o.get("status")))
            self.sleep(wait)
        raise AcmeError("خدمة الشهادات تأخرت بالرد، جرّب بعد قليل")

    def issue(self, domain, set_txt, clear_txt=None, propagate=20, log=lambda s: None):
        """يصدر شهادة لاسم واحد ← (شهادة PEM مع السلسلة, مفتاح الشهادة PEM)."""
        if not self.kid:
            self.account()
        log("طلب شهادة للاسم %s" % domain)
        _, hdr, out = self.post(self.directory()["newOrder"], {"identifiers": [{"type": "dns", "value": domain}]})
        order, order_url = json.loads(out), hdr["Location"]
        for az in order["authorizations"]:
            _, _, out = self.post(az, None); a = json.loads(out)
            if a.get("status") == "valid":
                continue
            ch = next((c for c in a["challenges"] if c["type"] == "dns-01"), None)
            if not ch:
                raise AcmeError("خدمة الشهادات لا تدعم التحقق بالـ DNS")
            set_txt(domain, txt_value(ch["token"], self.k)); log("تم وضع رمز التحقق على الاسم، بانتظار انتشاره")
            self.sleep(propagate)
            try:
                self.post(ch["url"], {})
                self._poll(az)
            finally:
                if clear_txt:
                    try:
                        clear_txt(domain)
                    except Exception:
                        pass
        log("تم التحقق من الاسم، جارٍ إصدار الشهادة")
        ck = new_key()
        csr = x509.CertificateSigningRequestBuilder().subject_name(x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, domain)])) \
            .add_extension(x509.SubjectAlternativeName([x509.DNSName(domain)]), False).sign(ck, hashes.SHA256())
        self.post(order["finalize"], {"csr": b64u(csr.public_bytes(serialization.Encoding.DER))})
        o = self._poll(order_url, bad=("invalid",))
        _, _, pem = self.post(o["certificate"], None)
        if b"BEGIN CERTIFICATE" not in pem:
            raise AcmeError("لم تصل الشهادة")
        return pem, key_pem(ck)


def duckdns_txt(token, opener=None):
    """دالتا وضع/مسح سطر TXT على DuckDNS (نفس رمز الاسم الثابت المحفوظ بالبرنامج)."""
    def call(domain, txt, clear=False):
        sub = domain.lower().replace(".duckdns.org", "")
        q = "domains=%s&token=%s&txt=%s&verbose=true%s" % (sub, token, txt, "&clear=true" if clear else "")
        with (opener or urllib.request.build_opener()).open("https://www.duckdns.org/update?" + q, timeout=20) as r:
            if not r.read().startswith(b"OK"):
                raise AcmeError("DuckDNS رفض الرمز: تأكد من الاسم والرمز")
    return (lambda d, v: call(d, v)), (lambda d: call(d, "removed", True))
