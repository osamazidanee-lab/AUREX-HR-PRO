"""100.24.0: جدار حماية AUREX — حظر تلقائي، سجل بالأسباب، جدار ويندوز والمايكروتك من داخل البرنامج.

  - كل محاولة فاشلة على خادم الجوال تُسجَّل بنوعها وعنوانها.
  - 3 محاولات خاطئة (قابل للتعديل) خلال 10 دقائق من نفس العنوان = حظر، والمدة تتصاعد إن عاد:
    24 ساعة ← 7 أيام ← 30 يوماً ← دائم.
  - الشبكة الداخلية والعناوين الموثوقة لا تُحظر أبداً.
  - الحظر يُطبَّق في خادم الجوال نفسه، وفي جدار ويندوز، وفي المايكروتك (إن فُعّلت).
  - كل فتح أو إغلاق لبورت وكل حظر وفك حظر يُكتب في السجل مع السبب ومن قام به.
لا علاقة لهذه الوحدة بالتفعيل/الترخيص.
"""
import base64, ipaddress, json, ssl, subprocess, sys, threading, time
from datetime import datetime

KINDS = {
    "sig": "توقيع طلب مزوّر", "replay": "إعادة إرسال طلب قديم", "unsigned": "طلب غير موقّع",
    "pair": "كود ربط خاطئ", "vcode": "كود تحقق (8 أحرف) خاطئ", "pin": "رقم موظف أو رمز خاطئ",
    "app": "تطبيق غير أصلي أو معدّل", "login": "دخول بكلمة سر خاطئة", "qr": "رمز QR غير صالح أو منتهي",
    "flood": "إغراق بالطلبات", "trap": "طرق بورت ممنوع (فخ)", "scan": "فحص بورتات", "manual": "حظر يدوي",
    "other": "طلب مرفوض",
}
INSTANT = {"trap", "scan", "flood"}                  # حظر فوري من أول مرة
STEPS = (86400, 7 * 86400, 30 * 86400, 0)            # 0 = دائم
STEP_AR = ("24 ساعة", "7 أيام", "30 يوماً", "دائم")
LOG_MAX = 600
SAFE_NETS = ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "100.64.0.0/10", "127.0.0.0/8", "169.254.0.0/16", "::1/128", "fc00::/7", "fe80::/10")

# البورتات الخطِرة التي تُغلق من الإنترنت (تبقى مفتوحة للشبكة الداخلية فقط)
DANGEROUS = (("RDP", "سطح المكتب البعيد", "3389", "لا يلزم من الإنترنت: أكثر بورت يُهاجَم"),
             ("SMB", "مشاركة الملفات", "445,139", "هدف الفيروسات والفدية الأول"),
             ("RPC", "خدمات ويندوز البعيدة", "135", "لا يلزم من الإنترنت"),
             ("SQL", "قاعدة البيانات SQL", "1433,1434", "للأجهزة الفرعية داخل الشبكة فقط"),
             ("VNC", "التحكم عن بعد VNC", "5900", "لا يلزم من الإنترنت"),
             ("SSH", "SSH / Telnet / FTP", "22,23,21", "لا يلزم من الإنترنت"))
RULE_PREFIX = "AUREX"


def _now_s(t=None):
    return datetime.fromtimestamp(t or time.time()).strftime("%Y-%m-%d %H:%M:%S")


def valid_ip(ip):
    try:
        ipaddress.ip_address(str(ip).strip()); return True
    except ValueError:
        return False


def in_nets(ip, nets):
    try:
        a = ipaddress.ip_address(ip)
    except ValueError:
        return False
    for n in nets:
        try:
            if a in ipaddress.ip_network(str(n).strip(), strict=False):
                return True
        except ValueError:
            continue
    return False


def public_ranges():
    """كل عناوين IPv4 العامة كنطاقات «من-إلى» (= الإنترنت بدون الشبكات الخاصة) لقواعد جدار ويندوز."""
    priv = sorted(ipaddress.ip_network(n) for n in SAFE_NETS if ":" not in n)
    out, start = [], 1 << 24                            # بدون 0.0.0.0/8
    for n in priv:
        a, b = int(n.network_address), int(n.broadcast_address)
        if a > start:
            out.append((start, a - 1))
        start = max(start, b + 1)
    if start <= 0xFFFFFFFF:
        out.append((start, 0xFFFFFFFF))
    return ",".join("%s-%s" % (ipaddress.IPv4Address(a), ipaddress.IPv4Address(b)) for a, b in out)


class Shield:
    """الحالة الدائمة في الإعدادات (shield_bans, shield_log) والعدّادات في الذاكرة."""
    def __init__(self, repo, now=time.time, runner=None, http=None):
        self.repo, self.now = repo, now
        self.lock = threading.RLock()
        self.fails = {}                               # ip -> [(t, kind)]
        self.runner = runner                          # لاختبارات netsh
        self.http = http                              # لاختبارات REST المايكروتك
        self.on_ban = None                            # يستدعيه البرنامج لإشعار تيليجرام/الجوال

    # ------------------------------------------------------------ الإعدادات
    def conf(self):
        r = self.repo
        def num(k, d, lo, hi):
            try:
                return max(lo, min(hi, int(float(r.setting(k, d)))))
            except (ValueError, TypeError):
                return d
        try:
            wl = [x for x in json.loads(r.setting("shield_whitelist", "[]") or "[]") if str(x).strip()]
        except ValueError:
            wl = []
        return {"on": r.setting("shield_on", "1") == "1", "max": num("shield_max", 3, 1, 20), "window": num("shield_window_min", 10, 1, 1440) * 60,
                "lan_safe": r.setting("shield_lan_safe", "1") == "1", "whitelist": wl,
                "win": r.setting("shield_win", "1") == "1", "mt": r.setting("shield_mt", "0") == "1", "notify": r.setting("shield_notify", "1") == "1"}

    # ------------------------------------------------------------ التخزين
    def _get(self, key, dflt):
        try:
            v = json.loads(self.repo.setting(key, "") or "null")
            return v if isinstance(v, type(dflt)) else dflt
        except ValueError:
            return dflt

    def bans(self):
        return self._get("shield_bans", {})

    def history(self):
        """عدد مرات حظر كل عنوان سابقاً (لتصاعد المدة) — يبقى بعد انتهاء الحظر."""
        return self._get("shield_hist", {})

    def log_rows(self):
        return self._get("shield_log", [])

    def _save_bans(self, b):
        self.repo.set_setting("shield_bans", json.dumps(b, ensure_ascii=False))

    def log(self, kind, ip="", what="", action="", reason="", by="النظام", n="", where=None):
        row = {"t": _now_s(self.now()), "kind": kind, "ip": ip, "what": what, "n": n, "action": action, "reason": reason, "by": by, "where": where or [], "note": ""}
        with self.lock:
            rows = self.log_rows(); rows.insert(0, row)
            self.repo.set_setting("shield_log", json.dumps(rows[:LOG_MAX], ensure_ascii=False))
        try:
            self.repo.audit("shield", "%s %s · %s" % (action or what, ip, reason))
        except Exception:
            pass
        return row

    def add_note(self, idx, note):
        with self.lock:
            rows = self.log_rows()
            if 0 <= idx < len(rows):
                rows[idx]["note"] = str(note)[:300]
                self.repo.set_setting("shield_log", json.dumps(rows, ensure_ascii=False))
                return True
        return False

    # ------------------------------------------------------------ القرار
    def is_safe(self, ip):
        c = self.conf()
        if in_nets(ip, c["whitelist"]):
            return True
        return c["lan_safe"] and in_nets(ip, SAFE_NETS)

    def is_banned(self, ip):
        t = self.now()
        with self.lock:
            b = self.bans(); x = b.get(ip)
            if not x:
                return False
            if x.get("until") and x["until"] <= t:                # انتهى الحظر
                b.pop(ip, None); self._save_bans(b)
                self.log("expire", ip, "انتهاء مدة الحظر", "فُك الحظر تلقائياً", "انتهت المدة (%s)" % x.get("dur", ""))
                self._enforce_async()
                return False
            return True

    def record(self, ip, kind="other", detail=""):
        """محاولة فاشلة. يرجع {"action": "watch"|"ban"|"safe"|"off", "n": رقم المحاولة, "max": الحد, "left": المتبقي}."""
        c = self.conf(); kind = kind if kind in KINDS else "other"
        if not c["on"]:
            return {"action": "off", "n": 0, "max": c["max"], "left": c["max"]}
        if not valid_ip(ip):
            return {"action": "safe", "n": 0, "max": c["max"], "left": c["max"]}
        t = self.now(); what = KINDS[kind] + (" — " + detail if detail else "")
        with self.lock:
            lst = [x for x in self.fails.get(ip, []) if x[0] > t - c["window"]] + [(t, kind)]
            self.fails[ip] = lst
            n = len(lst)
        if self.is_safe(ip):
            self.log(kind, ip, what, "تسجيل فقط", "عنوان من الشبكة الداخلية/موثوق: لا يُحظر", n="%d/%d" % (n, c["max"]))
            return {"action": "safe", "n": n, "max": c["max"], "left": max(0, c["max"] - n)}
        if kind in INSTANT or n >= c["max"]:
            secs = max(1, int(lst[-1][0] - lst[0][0])) if n > 1 else 0
            reason = ("%s، حظر فوري" % KINDS[kind]) if kind in INSTANT else ("%d محاولات (%s) خلال %d ثانية" % (n, KINDS[kind], secs))
            info = self.ban(ip, kind, reason, by="تلقائي")
            with self.lock:
                self.fails.pop(ip, None)
            return {"action": "ban", "n": n, "max": c["max"], "left": 0, "dur": info.get("dur", "")}
        self.log(kind, ip, what, "مراقبة: تحذير", "يُحظر عند المحاولة رقم %d" % c["max"], n="%d/%d" % (n, c["max"]))
        return {"action": "watch", "n": n, "max": c["max"], "left": c["max"] - n}

    def ban(self, ip, kind="manual", reason="", by="تلقائي", step=None):
        if not valid_ip(ip):
            raise ValueError("عنوان IP غير صالح")
        t = self.now()
        with self.lock:
            hist = self.history(); k = int(hist.get(ip, 0))
            st = min(k if step is None else step, len(STEPS) - 1)
            hist[ip] = k + 1; self.repo.set_setting("shield_hist", json.dumps(hist))
            secs = STEPS[st]; dur = STEP_AR[st]
            if k and step is None:
                reason += " · المرة %d لهذا العنوان، تصاعد المدة" % (k + 1)
            b = self.bans()
            b[ip] = {"until": (t + secs) if secs else 0, "since": t, "kind": kind, "reason": reason, "dur": dur, "times": k + 1, "by": by}
            self._save_bans(b)
        where = ["خادم AUREX"] + (["جدار ويندوز"] if self.conf()["win"] else []) + (["المايكروتك"] if self.conf()["mt"] else [])
        self.log(kind, ip, KINDS.get(kind, kind), "حُظر %s" % dur, reason, by=by, where=where)
        self._enforce_async(ip=ip, secs=secs, reason=reason)
        if self.conf()["notify"] and self.on_ban:
            try:
                self.on_ban(ip, dur, reason)
            except Exception:
                pass
        return b[ip]

    def unban(self, ip, by="المدير", note=""):
        with self.lock:
            b = self.bans()
            if b.pop(ip, None) is None:
                return False
            self._save_bans(b); self.fails.pop(ip, None)
        self.log("unban", ip, "فك حظر يدوي", "فُك الحظر", "ملاحظة: %s" % note if note else "بقرار المدير", by=by)
        self._enforce_async(unban=ip)
        return True

    def active_bans(self):
        t = self.now()
        out = []
        for ip, x in self.bans().items():
            if x.get("until") and x["until"] <= t:
                continue
            left = "دائم" if not x.get("until") else _left(x["until"] - t)
            out.append({"ip": ip, **x, "left": left})
        return sorted(out, key=lambda r: -r.get("since", 0))

    def stats(self):
        today = datetime.fromtimestamp(self.now()).strftime("%Y-%m-%d")
        rows = [r for r in self.log_rows() if r["t"].startswith(today)]
        return {"attempts": sum(1 for r in rows if r["kind"] in KINDS and r["kind"] != "manual"),
                "bans_today": sum(1 for r in rows if str(r["action"]).startswith("حُظر")), "banned": len(self.active_bans())}

    # ------------------------------------------------------------ التطبيق على الجدران
    def _enforce_async(self, **kw):
        th = threading.Thread(target=self._enforce, kwargs=kw, daemon=True)
        th.start()
        return th

    def _enforce(self, ip=None, secs=0, reason="", unban=None):
        c = self.conf()
        if c["win"]:
            try:
                win_sync_blocklist(self, runner=self.runner)
            except Exception:
                pass
        if c["mt"]:
            try:
                mt = MikroTik.from_repo(self.repo, http=self.http)
                if ip:
                    mt.block(ip, secs, reason)
                if unban:
                    mt.unblock(unban)
            except Exception:
                pass


def _left(s):
    s = int(max(0, s))
    if s >= 86400:
        return "%d يوماً" % (s // 86400) if s // 86400 > 2 else "%d يوم" % (s // 86400)
    return "%02d:%02d" % (s // 3600, (s % 3600) // 60)


# ================================================================ جدار ويندوز (netsh)
def _run(cmd, runner=None):
    if runner:
        return runner(cmd)
    if sys.platform != "win32":
        return 1, "جدار ويندوز متاح على ويندوز فقط"
    flags = 0x08000000                                       # CREATE_NO_WINDOW
    try:
        p = subprocess.run(cmd, capture_output=True, text=True, timeout=25, creationflags=flags, encoding="mbcs", errors="replace")
        return p.returncode, (p.stdout or "") + (p.stderr or "")
    except Exception as e:
        return 1, str(e)


def _netsh_add(name, direction="in", action="allow", proto="TCP", port="", remote="", runner=None):
    cmd = ["netsh", "advfirewall", "firewall", "add", "rule", "name=" + name, "dir=" + direction, "action=" + action, "enable=yes", "profile=any"]
    if proto:
        cmd.append("protocol=" + proto)
    if port:
        cmd.append("localport=" + port)
    if remote:
        cmd.append("remoteip=" + remote)
    return _run(cmd, runner)


def _netsh_del(name, runner=None):
    return _run(["netsh", "advfirewall", "firewall", "delete", "rule", "name=" + name], runner)


def iphone_ports(repo):
    """101.0.1: بورتا تطبيق الآيفون (الداخلي، الخارجي) إذا كان مفعّلاً، وإلا None.
    كانت قواعد ويندوز والمايكروتك تسمح ببورت الجوال وحده، فتمنع اتصالات الآيفون."""
    try:
        if repo is None or repo.setting("iphone_enabled", "0") != "1":
            return None
        return int(float(repo.setting("iphone_port", "8790") or 8790)), int(float(repo.setting("iphone_ext_port", "443") or 443))
    except (TypeError, ValueError):
        return None


IPHONE_RULE = "%s iPhone" % RULE_PREFIX


def win_rules(mobile_port, iphone_port=None):
    """القواعد التي يطبّقها البرنامج: (الاسم، الإجراء، البورت، النطاق، الوصف، السبب)."""
    out = [("%s Mobile" % RULE_PREFIX, "allow", str(mobile_port), "", "خادم الجوال AUREX", "مفتوح لتطبيق الجوال فقط: كل طلب مشفّر وموقّع")]
    if iphone_port:
        out.append((IPHONE_RULE, "allow", str(iphone_port), "", "خادم تطبيق الآيفون", "مفتوح لتطبيق المدير على الآيفون: اتصال مشفّر ودخول بالوجه أو البصمة"))
    for key, ar, ports, why in DANGEROUS:
        out.append(("%s Close %s" % (RULE_PREFIX, key), "block", ports, "internet", ar, why))
    return out


def win_apply(repo, mobile_port, runner=None, shield=None, by="المدير"):
    """يفتح بورت الجوال ويغلق البورتات الخطِرة من الإنترنت ويطبّق قائمة الحظر. يرجع [(اسم, نجح, رسالة)]."""
    pub = public_ranges(); res = []
    ip = iphone_ports(repo)
    if not ip:
        _netsh_del(IPHONE_RULE, runner)                       # الآيفون متوقف: لا يبقى بورته مفتوحاً
    for name, act, port, scope, ar, why in win_rules(mobile_port, ip[0] if ip else None):
        _netsh_del(name, runner)
        rc, out = _netsh_add(name, "in", act, "TCP", port, pub if scope == "internet" else "", runner)
        if act == "block":                                   # نفس البورتات على UDP (مثل SQL Browser 1434)
            _netsh_del(name + " UDP", runner); _netsh_add(name + " UDP", "in", "block", "UDP", port, pub, runner)
        res.append((ar, rc == 0, "" if rc == 0 else _short(out)))
        if shield:
            shield.log("port", "", "%s البورت %s، %s" % ("فتح" if act == "allow" else "إغلاق", port, ar), "فُتح" if act == "allow" else "أُغلق من الإنترنت",
                       why if rc == 0 else "تعذّر: " + _short(out), by=by, where=["جدار ويندوز"])
    if shield:
        ok, msg = win_sync_blocklist(shield, runner=runner)
        res.append(("قائمة الحظر AUREX", ok, msg))
    repo.set_setting("shield_win_applied", _now_s())
    return res


def win_close_mobile(repo, runner=None, shield=None, by="المدير", reason="إغلاق الوصول الخارجي"):
    rc, out = _netsh_del("%s Mobile" % RULE_PREFIX, runner)
    if shield:
        shield.log("port", "", "إغلاق بورت الجوال %s" % repo.num_setting("mobile_port", 8787), "أُغلق", reason, by=by, where=["جدار ويندوز"])
    return rc == 0


def win_remove(repo, runner=None, shield=None, by="المدير"):
    names = ["%s Mobile" % RULE_PREFIX, IPHONE_RULE, "%s Block-List" % RULE_PREFIX] + ["%s Close %s" % (RULE_PREFIX, k) for k, *_ in DANGEROUS] + ["%s Close %s UDP" % (RULE_PREFIX, k) for k, *_ in DANGEROUS]
    for n in names:
        _netsh_del(n, runner)
    if shield:
        shield.log("port", "", "إزالة كل قواعد AUREX من جدار ويندوز", "أُزيلت", "بقرار المدير", by=by, where=["جدار ويندوز"])
    repo.set_setting("shield_win_applied", "")
    return True


def win_sync_blocklist(shield, runner=None):
    """قاعدة واحدة «AUREX Block-List» تحظر كل العناوين المحظورة حالياً."""
    ips = [b["ip"] for b in shield.active_bans() if valid_ip(b["ip"])]
    name = "%s Block-List" % RULE_PREFIX
    _netsh_del(name, runner)
    if not ips:
        return True, "لا توجد عناوين محظورة"
    rc, out = _netsh_add(name, "in", "block", "any", "", ",".join(ips[:900]), runner)
    return rc == 0, ("%d عنوان" % len(ips)) if rc == 0 else _short(out)


def win_status(mobile_port, runner=None, iphone_port=None):
    """[(الوصف، البورت، الحالة، السبب)] — الحالة: مفتوح/مغلق/غير مطبّق."""
    out = []
    for name, act, port, scope, ar, why in win_rules(mobile_port, iphone_port):
        rc, txt = _run(["netsh", "advfirewall", "firewall", "show", "rule", "name=" + name], runner)
        applied = rc == 0 and name.lower() in (txt or "").lower()
        st = ("مفتوح" if act == "allow" else "مغلق من الإنترنت") if applied else "غير مطبّق"
        out.append((ar, port, st, why))
    return out


def _short(s):
    s = " ".join(str(s or "").split())
    if "elevation" in s.lower() or "administrator" in s.lower() or "requires" in s.lower():
        return "يحتاج تشغيل البرنامج كمسؤول (Run as administrator)"
    return s[:160]


# ================================================================ المايكروتك (RouterOS 7 REST API)
MT_LIST = "aurex_black"


def mt_rules(lan_net, server, int_port, ext_port, opts=None, iphone=None):
    """نموذج واحد للقواعد: يُستخدم للتطبيق عبر REST ولتوليد الأوامر اليدوية. كل قاعدة: (المسار, الحقول, الشرح).
    iphone = (البورت الداخلي، الخارجي) لتطبيق الآيفون إن كان مفعّلاً (101.0.1)."""
    o = {"nat": True, "black": True, "trap": True, "scan": True, "limit": True, **(opts or {})}
    out = []
    if o["nat"]:
        out.append(("ip/firewall/nat", {"chain": "dstnat", "dst-address-type": "local", "protocol": "tcp", "dst-port": str(ext_port), "action": "dst-nat",
                                        "to-addresses": server, "to-ports": str(int_port), "comment": "AUREX-NAT"}, "تحويل البورت الخارجي إلى السيرفر"))
        out.append(("ip/firewall/nat", {"chain": "srcnat", "src-address": lan_net, "dst-address": server, "protocol": "tcp", "dst-port": str(int_port),
                                        "action": "masquerade", "comment": "AUREX-hairpin"}, "يعمل العنوان الخارجي من داخل الشركة أيضاً"))
        if iphone:
            out.append(("ip/firewall/nat", {"chain": "dstnat", "dst-address-type": "local", "protocol": "tcp", "dst-port": str(iphone[1]), "action": "dst-nat",
                                            "to-addresses": server, "to-ports": str(iphone[0]), "comment": "AUREX-NAT-iPhone"}, "تحويل بورت الآيفون الخارجي إلى السيرفر"))
            out.append(("ip/firewall/nat", {"chain": "srcnat", "src-address": lan_net, "dst-address": server, "protocol": "tcp", "dst-port": str(iphone[0]),
                                            "action": "masquerade", "comment": "AUREX-hairpin-iPhone"}, "الآيفون يعمل بالرابط من داخل الشركة أيضاً"))
    if o["black"]:
        out.append(("ip/firewall/raw", {"chain": "prerouting", "src-address-list": MT_LIST, "action": "drop", "comment": "AUREX: blacklist"}, "قطع المحظورين من أول نقطة"))
    if o["trap"]:
        out.append(("ip/firewall/filter", {"chain": "input", "in-interface-list": "WAN", "protocol": "tcp", "dst-port": "21,22,23,445,1433,3306,3389,5900,8080",
                                           "connection-state": "new", "action": "add-src-to-address-list", "address-list": MT_LIST, "address-list-timeout": "30d",
                                           "log": "yes", "log-prefix": "AUREX-TRAP", "comment": "AUREX: honeypot", "place-before": "0"}, "فخ: من يطرق بورتات الاختراق يُحظر 30 يوماً"))
    if o["scan"]:
        out.append(("ip/firewall/filter", {"chain": "input", "in-interface-list": "WAN", "protocol": "tcp", "psd": "21,3s,3,1", "action": "add-src-to-address-list",
                                           "address-list": MT_LIST, "address-list-timeout": "7d", "log": "yes", "log-prefix": "AUREX-SCAN", "comment": "AUREX: port scan",
                                           "place-before": "0"}, "كشف فحص البورتات: حظر 7 أيام"))
    if o["limit"]:
        base = {"chain": "forward", "in-interface-list": "WAN", "dst-address": server}
        out.append(("ip/firewall/filter", {**base, "connection-state": "invalid", "action": "drop", "comment": "AUREX: invalid"}, "رمي الحزم غير الصالحة"))
        out.append(("ip/firewall/filter", {**base, "protocol": "tcp", "dst-port": str(int_port), "connection-limit": "10,32", "action": "add-src-to-address-list",
                                           "address-list": MT_LIST, "address-list-timeout": "1d", "comment": "AUREX: >10 concurrent"}, "أكثر من 10 اتصالات معاً = حظر يوم"))
        out.append(("ip/firewall/filter", {**base, "protocol": "tcp", "dst-port": str(int_port), "connection-state": "new", "connection-nat-state": "dstnat",
                                           "dst-limit": "30/1m,15,src-address/1m", "action": "accept", "comment": "AUREX: normal rate"}, "السماح بالمعدل الطبيعي"))
        out.append(("ip/firewall/filter", {**base, "protocol": "tcp", "dst-port": str(int_port), "connection-state": "new", "connection-nat-state": "dstnat",
                                           "action": "add-src-to-address-list", "address-list": MT_LIST, "address-list-timeout": "1d", "comment": "AUREX: flood"}, "إغراق = حظر يوم"))
        if iphone:
            out.append(("ip/firewall/filter", {**base, "protocol": "tcp", "dst-port": str(iphone[0]), "connection-state": "new", "connection-nat-state": "dstnat",
                                               "dst-limit": "60/1m,30,src-address/1m", "action": "accept", "comment": "AUREX: iPhone"}, "السماح لتطبيق الآيفون بالمعدل الطبيعي"))
        out.append(("ip/firewall/filter", {**base, "connection-state": "new", "action": "drop", "comment": "AUREX: nothing else to server"}, "لا شيء آخر يصل للسيرفر"))
    return out


HARDEN = ["/ip service disable telnet,ftp,www,api", "/ip service set winbox address={lan}", "/ip service set ssh address={lan}",
          "/tool mac-server set allowed-interface-list=LAN", "/tool mac-server mac-winbox set allowed-interface-list=LAN",
          "/ip neighbor discovery-settings set discover-interface-list=LAN", "/ip proxy set enabled=no", "/ip socks set enabled=no"]


def mt_script(lan_net, server, int_port, ext_port, opts=None, harden=True, iphone=None):
    """أوامر جاهزة للّصق في Winbox ← New Terminal (لمن لا يريد الربط التلقائي)."""
    lines = ["# AUREX HR PRO: قواعد حماية المايكروتك (%s)" % _now_s(), "# السيرفر %s:%s ← البورت الخارجي %s" % (server, int_port, ext_port),
             '/ip firewall nat remove [find comment~"AUREX"]', '/ip firewall filter remove [find comment~"AUREX"]', '/ip firewall raw remove [find comment~"AUREX"]']
    cur = ""
    if iphone:
        lines.insert(2, "# الآيفون: %s ← السيرفر %s:%s" % (iphone[1], server, iphone[0]))
    for path, f, why in mt_rules(lan_net, server, int_port, ext_port, opts, iphone):
        p = "/" + path.replace("/", " ")
        if p != cur:
            lines.append(p); cur = p
        lines.append("# " + why)
        lines.append("add " + " ".join('%s=%s' % (k, ('"%s"' % v) if (" " in str(v) or "~" in str(v)) else v) for k, v in f.items()))
    if harden:
        lines.append("# تحصين الراوتر نفسه (الخدمات للشبكة الداخلية فقط)")
        lines += [h.format(lan=lan_net) for h in HARDEN]
    return "\n".join(lines)


# 100.30.1 (F15): كلمة سر المايكروتك لم تعد في القاعدة المشتركة (كانت تُقرأ من كل جهاز فرعي). تُحفظ محلياً
# بحماية ويندوز (DPAPI — vault.py) على الجهاز الذي يضبط الراوتر فقط، وتُنقل القيمة القديمة من القاعدة إليه
# أول تشغيل على الجهاز الرئيسي ثم تُمسح من القاعدة. وشهادة الراوتر تُثبَّت عند أول اتصال ناجح (TOFU) ويُرفض
# أي تغيّر لها (أو لعنوان الراوتر) حتى يعيد المدير ضبط التثبيت من نفس شاشة الإعدادات.
MT_VAULT = "mt_pass"
MT_PIN = "mt_pin"


class MikroTikPinError(ValueError):
    """شهادة الراوتر تغيّرت عن المثبّتة — نرفض إرسال كلمة السر."""


def _vault():
    from . import vault
    return vault


def mt_password(repo):
    """كلمة سر المايكروتك: المحفوظة محلياً أولاً، ثم (للتوافق فقط، قبل الترحيل) القيمة القديمة في القاعدة."""
    v = _vault()
    try:
        pw = v.recall(MT_VAULT) if v.supported() else None
    except Exception:
        pw = None
    return pw or repo.secret("mt_pass") or ""


def set_mt_password(repo, pw):
    """يحفظ كلمة السر محلياً (DPAPI) ويمسحها من القاعدة. إن تعذّر DPAPI (ليس ويندوز/فشل) تبقى بالقاعدة كما كانت
    حتى لا ينقطع الربط. يرجع True لو حُفظت محلياً."""
    v = _vault()
    ok = False
    try:
        ok = bool(pw) and v.supported() and v.remember(MT_VAULT, pw) and v.recall(MT_VAULT) == pw
    except Exception:
        ok = False
    if ok:
        if repo.secret("mt_pass"):
            repo.set_secret("mt_pass", "")
        return True
    repo.set_secret("mt_pass", pw)
    return False


def mt_migrate(repo):
    """أول تشغيل بعد التحديث على الجهاز الرئيسي/المنفرد: ينقل كلمة السر القديمة من القاعدة إلى التخزين المحلي
    المحمي ويمسحها من القاعدة. لا يُستدعى على الأجهزة الفرعية (لا تحتاجها). يرجع True لو نُقلت."""
    old = repo.secret("mt_pass")
    if not old:
        return False
    v = _vault()
    try:
        have = v.recall(MT_VAULT) if v.supported() else None
    except Exception:
        have = None
    if have and have == old:
        repo.set_secret("mt_pass", ""); return True
    if have:                       # محفوظة محلياً ومختلفة: المحلية هي الأحدث — نمسح القديمة فقط
        repo.set_secret("mt_pass", ""); return True
    return set_mt_password(repo, old)


def _pin_get():
    v = _vault()
    try:
        raw = v.recall(MT_PIN) if v.supported() else None
        return json.loads(raw) if raw else None
    except Exception:
        return None


def _pin_set(host, port, fp):
    v = _vault()
    try:
        if v.supported():
            v.remember(MT_PIN, json.dumps({"host": host, "port": int(port), "fp": fp}))
    except Exception:
        pass


def mt_pin_info():
    """{"host","port","fp"} للشهادة المثبّتة على هذا الجهاز، أو None."""
    return _pin_get()


def mt_pin_reset():
    """يمسح تثبيت شهادة الراوتر — الاتصال التالي يثبّت الشهادة الجديدة (للمدير بعد تغيير الراوتر/شهادته)."""
    v = _vault()
    try:
        v.forget(MT_PIN)
    except Exception:
        pass


def _fp(der):
    import hashlib
    return hashlib.sha256(der or b"").hexdigest()


def fp_text(fp):
    return ":".join(fp[i:i + 2] for i in range(0, min(len(fp), 64), 2)).upper()


class MikroTik:
    """REST API (RouterOS 7.1+): https://router/rest/... بمستخدم صلاحياته محدودة."""
    def __init__(self, host, user, pw, port=443, http=None, timeout=8, connect=None):
        self.host, self.user, self.pw, self.port, self.http, self.timeout = host.strip(), user, pw, int(port or 443), http, timeout
        self.connect = connect            # للاختبارات: connect(host, port, timeout) -> اتصال HTTPS له sock.getpeercert(True)

    @classmethod
    def from_repo(cls, repo, http=None):
        host = repo.setting("mt_host", "")
        if not host:
            raise ValueError("اكتب عنوان المايكروتك أولاً")
        return cls(host, repo.setting("mt_user", ""), mt_password(repo), repo.num_setting("mt_port", 443), http)

    def _open(self):
        if self.connect:
            return self.connect(self.host, self.port, self.timeout)
        import http.client
        ctx = ssl.create_default_context(); ctx.check_hostname = False; ctx.verify_mode = ssl.CERT_NONE   # شهادة ذاتية — نتحقق بالتثبيت أدناه
        c = http.client.HTTPSConnection(self.host, self.port, timeout=self.timeout, context=ctx)
        c.connect()
        return c

    def _check_pin(self, conn):
        """يقارن بصمة شهادة الراوتر بالمثبّتة قبل إرسال أي كلمة سر. أول اتصال: تُثبَّت (TOFU)."""
        try:
            der = conn.sock.getpeercert(True)
        except Exception:
            der = None
        if not der:
            raise MikroTikPinError("تعذّر قراءة شهادة الراوتر: لم تُرسل كلمة المرور")
        fp, pin = _fp(der), _pin_get()
        if pin is None:
            return fp, True                 # يُثبَّت بعد نجاح الدخول
        if pin.get("fp") != fp or str(pin.get("host", "")).strip().lower() != self.host.lower() or int(pin.get("port") or 0) != self.port:
            raise MikroTikPinError("شهادة الراوتر أو عنوانه تغيّر عن المثبّت على هذا الجهاز (%s:%s)، لم تُرسل كلمة المرور. "
                                   "إن كنت غيّرت الراوتر أو شهادته بنفسك اضغط «إعادة ضبط تثبيت الشهادة» في إعدادات المايكروتك، "
                                   "وإلا فقد يكون هناك جهاز ينتحل الراوتر." % (pin.get("host", ""), pin.get("port", "")))
        return fp, False

    def _req(self, method, path, body=None):
        url = "https://%s:%d/rest/%s" % (self.host, self.port, path)
        if self.http:
            return self.http(method, url, body)
        data = json.dumps(body).encode() if body is not None else None
        headers = {"Authorization": "Basic " + base64.b64encode(("%s:%s" % (self.user, self.pw)).encode()).decode(),
                   "Content-Type": "application/json"}
        try:
            conn = self._open()
        except Exception as e:
            raise ValueError("تعذّر الوصول للمايكروتك (%s)، فعّل خدمة www-ssl على الراوتر" % e)
        try:
            fp, first = self._check_pin(conn)
            try:
                conn.request(method, "/rest/" + path, body=data, headers=headers)
                r = conn.getresponse(); raw = r.read(); code = r.status
            except Exception as e:
                raise ValueError("تعذّر الوصول للمايكروتك (%s)، فعّل خدمة www-ssl على الراوتر" % e)
        finally:
            try:
                conn.close()
            except Exception:
                pass
        if code >= 400:
            try:
                msg = json.loads(raw).get("detail") or getattr(r, "reason", "") or code
            except Exception:
                msg = getattr(r, "reason", "") or code
            if code == 401:
                msg = "اسم المستخدم أو كلمة المرور خاطئة"
            raise ValueError("المايكروتك: %s" % msg)
        if first:
            _pin_set(self.host, self.port, fp)      # أول دخول ناجح: تثبيت الشهادة
        try:
            return json.loads(raw) if raw else {}
        except ValueError:
            raise ValueError("المايكروتك: رد غير مفهوم")

    def test(self):
        r = self._req("GET", "system/resource")
        return {"version": r.get("version", ""), "board": r.get("board-name", ""), "uptime": r.get("uptime", "")}

    def block(self, ip, secs=0, reason=""):
        body = {"list": MT_LIST, "address": ip, "comment": ("AUREX: " + reason)[:120]}
        if secs:
            body["timeout"] = "%ds" % int(secs)
        try:
            return self._req("PUT", "ip/firewall/address-list", body)
        except ValueError as e:
            if "already" in str(e):
                return {}
            raise

    def unblock(self, ip):
        n = 0
        for x in self._req("GET", "ip/firewall/address-list?list=%s&address=%s" % (MT_LIST, ip)) or []:
            self._req("DELETE", "ip/firewall/address-list/%s" % x[".id"]); n += 1
        return n

    def blocked(self):
        return [{"ip": x.get("address", ""), "timeout": x.get("timeout", ""), "comment": x.get("comment", ""), "dynamic": x.get("dynamic") == "true"}
                for x in (self._req("GET", "ip/firewall/address-list?list=%s" % MT_LIST) or [])]

    def remove_rules(self):
        n = 0
        for path in ("ip/firewall/nat", "ip/firewall/filter", "ip/firewall/raw"):
            for x in self._req("GET", path) or []:
                if str(x.get("comment", "")).startswith("AUREX"):
                    self._req("DELETE", "%s/%s" % (path, x[".id"])); n += 1
        return n

    def apply(self, lan_net, server, int_port, ext_port, opts=None, iphone=None):
        """يحذف قواعد AUREX القديمة ثم يضيف الجديدة. يرجع [(الشرح، نجح، رسالة)]."""
        self.remove_rules(); res = []
        for path, f, why in mt_rules(lan_net, server, int_port, ext_port, opts, iphone):
            f = dict(f)
            if f.pop("place-before", None) is not None:
                first = (self._req("GET", path) or [])
                if first:
                    f["place-before"] = first[0][".id"]
            try:
                self._req("PUT", path, f); res.append((why, True, ""))
            except ValueError as e:
                res.append((why, False, str(e)))
        return res

def mt_sync(shield, mt):
    """يستورد ما حظره المايكروتك بنفسه (الفخ/فحص البورتات/الإغراق) إلى سجل البرنامج."""
    known = shield.bans(); n = 0
    for b in mt.blocked():
        ip = b["ip"]
        if not valid_ip(ip) or ip in known:
            continue
        cm = b["comment"] or ""
        kind = "trap" if "TRAP" in cm.upper() or not cm else ("scan" if "SCAN" in cm.upper() else "flood")
        with shield.lock:
            bb = shield.bans(); bb[ip] = {"until": 0 if not b["timeout"] else shield.now() + _ros_secs(b["timeout"]), "since": shield.now(), "kind": kind,
                                         "reason": "%s، كشفه المايكروتك" % KINDS[kind], "dur": b["timeout"] or "دائم", "times": 1, "by": "المايكروتك"}
            shield._save_bans(bb)
        shield.log(kind, ip, KINDS[kind], "حُظر (المايكروتك)", "كشفه المايكروتك ومزامنته مع البرنامج", by="المايكروتك", where=["المايكروتك"]); n += 1
    return n


def _ros_secs(s):
    """«1d2h3m4s» أو «6d23:59:10» ← ثوانٍ."""
    s = str(s or ""); tot = 0; num = ""
    if ":" in s:
        d, _, hms = s.rpartition("d") if "d" in s else ("0", "", s)
        h, m, sec = (hms.split(":") + ["0", "0"])[:3]
        try:
            return int(d or 0) * 86400 + int(h) * 3600 + int(m) * 60 + int(sec)
        except ValueError:
            return 0
    mult = {"w": 604800, "d": 86400, "h": 3600, "m": 60, "s": 1}
    for ch in s:
        if ch.isdigit():
            num += ch
        elif ch in mult and num:
            tot += int(num) * mult[ch]; num = ""
    return tot
