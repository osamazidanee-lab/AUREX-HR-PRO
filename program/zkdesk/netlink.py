"""100.25.0: تجهيز اتصال الجوالات من شاشة «ربط جوال المدير» — كل شيء من مكان واحد.

  - set_ports(): تغيير بورت البرنامج و/أو البورت الخارجي ← ينتقل لجدار ويندوز + المايكروتك + الراوتر (UPnP) + الخادم + الرمز.
  - watch(): كل 5 دقائق — إذا تغيّر عنوان الإنترنت يُحدَّث العنوان الخارجي، ويُرجَع ما انحذف من قواعد المايكروتك (إصلاح ذاتي).
  - check() / fix_all(): فحص شامل بسبع خطوات، وإصلاح كل ما يمكن إصلاحه تلقائياً.
  - سياسة جوالات الموظفين: داخل الشركة فقط + استثناء أجهزة محددة، والموقع GPS بقرار مدير النظام.
"""
import json
from datetime import datetime

from . import extaccess, netsys, shield as SH

LOG_KEY, LOG_MAX = "netlink_log", 60
LAN_ONLY_MSG = "التطبيق يعمل من داخل الشركة فقط وعلى شبكتها، اتصل بشبكة الـWi-Fi الخاصة بالعمل وحاول مجدداً"
GPS_MODES = (("off", "معطّل"), ("warn", "تسجيل فقط"), ("block", "إلزامي ضمن النطاق"))


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M")


# ------------------------------------------------------------------ سجل التحديث التلقائي
def log(repo, ok, text):
    """ok: True نجح · False فشل · None تنبيه."""
    try:
        rows = json.loads(repo.setting(LOG_KEY, "[]") or "[]")
    except ValueError:
        rows = []
    rows.insert(0, {"t": _now(), "ok": ok, "text": text})
    repo.set_setting(LOG_KEY, json.dumps(rows[:LOG_MAX], ensure_ascii=False))


def log_rows(repo):
    try:
        return json.loads(repo.setting(LOG_KEY, "[]") or "[]")
    except ValueError:
        return []


# ------------------------------------------------------------------ أدوات
def is_admin():
    """هل البرنامج يعمل كمسؤول؟ (None = غير معروف على هذا النظام)."""
    try:
        if netsys.is_windows():
            import ctypes
            return bool(ctypes.windll.shell32.IsUserAnAdmin())
        import os
        return os.geteuid() == 0
    except Exception:
        return None


def check_port(p, name="البورت"):
    try:
        p = int(p)
    except (TypeError, ValueError):
        raise ValueError("%s غير صالح" % name)
    if not 1024 <= p <= 65535:
        raise ValueError("%s يجب أن يكون بين 1024 و 65535" % name)
    return p


def random_port(avoid=()):
    import secrets
    while True:
        p = 20000 + secrets.randbelow(40000)
        if p not in avoid and p not in (33890, 44300):
            return p


def ext_host(repo):
    x = repo.setting("mobile_external", "") or ""
    return x.rsplit(":", 1)[0] if ":" in x else x


def int_port(repo):
    return int(repo.num_setting("mobile_port", 8787) or 8787)


def ext_port(repo):
    return int(float(repo.setting("ext_port", "48787") or 48787))


def mt_on(repo):
    return repo.setting("shield_mt", "0") == "1" and bool(repo.setting("mt_host", ""))


def _mt(repo, factory=None):
    return (factory or SH.MikroTik.from_repo)(repo)


def _lan_net(repo, lan):
    return repo.setting("mt_lan", "") or ".".join(lan.split(".")[:3]) + ".0/24"


def mt_apply(repo, mt=None, factory=None):
    from . import mobile
    lan = mobile.lan_ip()
    mt = mt or _mt(repo, factory)
    return mt.apply(_lan_net(repo, lan), repo.setting("mt_server", "") or lan, int_port(repo), ext_port(repo), iphone=SH.iphone_ports(repo))


def mt_nat_ok(repo, mt):
    """قاعدتا AUREX في NAT (التحويل + الـ hairpin) موجودتان وعلى البورتات الحالية؟ ← (تحويل، hairpin).
    101.0.1: إذا كان الآيفون مفعّلاً، تُحسب قاعدتاه أيضاً (فتُعاد تلقائياً إن حُذفت)."""
    nat = [x for x in (mt._req("GET", "ip/firewall/nat") or []) if str(x.get("comment", "")).startswith("AUREX")]
    has = lambda e, i: any(x.get("chain") == "dstnat" and str(x.get("dst-port")) == str(e) and str(x.get("to-ports")) == str(i) for x in nat)
    hp_ok = lambda i: any(x.get("chain") == "srcnat" and str(x.get("dst-port")) == str(i) for x in nat)
    fwd, hp = has(ext_port(repo), int_port(repo)), hp_ok(int_port(repo))
    ip = SH.iphone_ports(repo)
    if ip:
        fwd, hp = fwd and has(ip[1], ip[0]), hp and hp_ok(ip[0])
    return fwd, hp


def mt_iphone_ok(repo, mt):
    """قاعدة تحويل الآيفون موجودة على المايكروتك؟ (None إذا كان الآيفون متوقفاً)."""
    ip = SH.iphone_ports(repo)
    if not ip:
        return None
    nat = mt._req("GET", "ip/firewall/nat") or []
    return any(x.get("chain") == "dstnat" and str(x.get("dst-port")) == str(ip[1]) and str(x.get("to-ports")) == str(ip[0])
               and str(x.get("comment", "")).startswith("AUREX") for x in nat)


# ------------------------------------------------------------------ تغيير البورتات
def set_ports(repo, new_int, new_ext, shield=None, by="المدير", restart=None, runner=None, mt_factory=None, upnp=None):
    """يحفظ البورتين ويطبّقهما على كل شيء. يرجع [(الخطوة، نجح، رسالة)] — None = لا ينطبق."""
    new_int = check_port(new_int, "بورت البرنامج"); new_ext = check_port(new_ext, "البورت الخارجي")
    old_int, old_ext = int_port(repo), ext_port(repo)
    repo.set_setting("mobile_port", new_int); repo.set_setting("ext_port", new_ext)
    out = [("حفظ البورتات", True, "%d ← %d" % (new_ext, new_int))]
    h = ext_host(repo)
    if h and repo.setting("ext_mode", "") != "tunnel":                       # 100.25.1: العنوان الخارجي يتبع البورت دائماً
        repo.set_setting("mobile_external", "%s:%d" % (h, new_ext))
    if repo.setting("ext_on", "0") == "1" and repo.setting("ext_mode", "") != "tunnel":
        if repo.setting("ext_mode", "") == "upnp":
            try:
                rep = (upnp or extaccess.enable)(repo, "upnp", new_ext, repo.setting("ext_ddns", ""), repo.secret("ddns_token") or "")
                out.append(("الراوتر (UPnP)", bool(rep.get("ok")), "؛ ".join(rep.get("steps", []))[:160]))
            except Exception as e:
                out.append(("الراوتر (UPnP)", False, str(e)[:160]))
    if netsys.is_windows() or runner:
        res = SH.win_apply(repo, new_int, runner=runner, shield=shield, by=by)
        ok = all(o for _, o, _ in res)
        out.append(("جدار ويندوز", ok, "البورت %d مفتوح والقديم %d أُغلق" % (new_int, old_int) if ok else "؛ ".join(m for _, o, m in res if not o)[:160]))
    else:
        out.append(("جدار ويندوز", None, "ليس ويندوز"))
    if mt_on(repo):
        try:
            res = mt_apply(repo, factory=mt_factory); ok = all(x[1] for x in res)
            out.append(("المايكروتك", ok, "تحويل %d ← %d" % (new_ext, new_int) if ok else "؛ ".join(x[2] for x in res if not x[1])[:160]))
        except ValueError as e:
            out.append(("المايكروتك", False, str(e)[:160]))
    else:
        out.append(("المايكروتك", None, "غير مربوط"))
    if restart:
        err = restart()
        out.append(("إعادة تشغيل الخادم", not err, err or "يعمل على %d" % new_int))
    out.append(("الرمز للجوالات", True, "الرموز الجديدة تحمل البورت الجديد"))
    msg = "تغيير البورتات: الداخلي %d ← %d، الخارجي %d ← %d" % (old_int, new_int, old_ext, new_ext)
    log(repo, all(o is not False for _, o, _ in out), msg)
    if shield:
        shield.log("port", "", msg, "طُبّق" if all(o is not False for _, o, _ in out) else "جزئياً", "من شاشة ربط جوال المدير", by=by,
                   where=["جدار ويندوز", "المايكروتك"] if mt_on(repo) else ["جدار ويندوز"])
    return out


# ------------------------------------------------------------------ المراقبة التلقائية
def watch(repo, shield=None, public=None, mt_factory=None, notify=None):
    """يُستدعى كل 5 دقائق على السيرفر. يرجع {ip_changed:(قديم,جديد), healed:[…], failed:[…]}."""
    out = {"healed": [], "failed": []}
    if repo.setting("mobile_enabled", "0") != "1" and not SH.iphone_ports(repo):
        return out
    if repo.setting("nl_ipwatch", "1") == "1" and repo.setting("ext_on", "0") == "1" and repo.setting("ext_mode", "") != "tunnel":
        pub = (public or extaccess.public_ip)()
        old = repo.setting("nl_last_ip", "")
        if pub and pub != old:
            repo.set_setting("nl_last_ip", pub)
            if old:
                out["ip_changed"] = (old, pub)
                if not repo.setting("ext_ddns", ""):
                    repo.set_setting("mobile_external", "%s:%d" % (pub, ext_port(repo)))
                    txt = "تغيّر عنوان الإنترنت من %s إلى %s ← تحدّث العنوان الخارجي والرمز" % (old, pub)
                else:
                    txt = "تغيّر عنوان الإنترنت من %s إلى %s ← الاسم الثابت %s يتبعه" % (old, pub, repo.setting("ext_ddns", ""))
                log(repo, True, txt)
                if notify:
                    notify("تغيّر عنوان الإنترنت", txt)
    if mt_on(repo) and repo.setting("nl_heal", "1") == "1" and (repo.setting("ext_on", "0") == "1" or SH.iphone_ports(repo)):
        try:
            mt = _mt(repo, mt_factory); fwd, hp = mt_nat_ok(repo, mt)
            if not (fwd and hp):
                res = mt_apply(repo, mt); ok = all(x[1] for x in res)
                txt = "قاعدة %s حُذفت أو تغيّرت على المايكروتك ← %s" % ("تحويل البورت" if not fwd else "الـ hairpin", "أُعيدت تلقائياً" if ok else "تعذّرت الإعادة")
                log(repo, None if ok else False, txt); (out["healed"] if ok else out["failed"]).append(txt)
                if notify:
                    notify("المايكروتك", txt)
        except ValueError as e:
            txt = "تعذّر الدخول للمايكروتك: %s" % str(e)[:120]
            last = log_rows(repo)[:1]
            if not (last and last[0].get("text") == txt):
                log(repo, False, txt)
                if notify:
                    notify("المايكروتك", txt)
            out["failed"].append(txt)
    if out["healed"] or out["failed"] or out.get("ip_changed"):
        repo.set_setting("nl_last_check", _now())
    return out


# ------------------------------------------------------------------ الفحص الشامل
def check(repo, server=None, runner=None, mt_factory=None, reach=None, admin=None):
    """سبع خطوات ← [{k, ok (True/False/None), title, detail, fix}]."""
    from . import mobile
    rows = []
    add = lambda k, ok, title, detail="", fix="": rows.append({"k": k, "ok": ok, "title": title, "detail": detail, "fix": fix})
    adm = is_admin() if admin is None else admin
    add("admin", adm if adm is not None else None, "البرنامج يعمل كمسؤول", "Administrator" if adm else "",
        "" if adm else "أغلق البرنامج وافتحه من جديد، يطلب صلاحية المسؤول تلقائياً")
    running = bool(server and server.httpd)
    add("server", running, "خادم الجوال يعمل", "%s:%d" % (mobile.lan_ip(), int_port(repo)) if running else "",
        "" if running else "اضغط «إصلاح كل المشاكل» لتشغيله (أو قد يكون البورت مستعملاً، غيّره)")
    if netsys.is_windows() or runner:
        try:
            st = SH.win_status(int_port(repo), runner=runner, iphone_port=(SH.iphone_ports(repo) or (None,))[0])
            mob = next((x for x in st if "الجوال" in x[0] or x[1] == str(int_port(repo))), None)
            ok = bool(mob and "مفتوح" in mob[2])
            add("win", ok, "جدار ويندوز: بورت البرنامج مفتوح والخطِر مغلق", "البورت %d" % int_port(repo) if ok else "",
                "" if ok else "اضغط «إصلاح كل المشاكل»: يطبّق قواعد ويندوز (يحتاج مسؤول)")
        except Exception as e:
            add("win", False, "جدار ويندوز", str(e)[:100], "شغّل البرنامج كمسؤول ثم أعد الفحص")
    else:
        add("win", None, "جدار ويندوز", "ليس ويندوز")
    ext = repo.setting("ext_on", "0") == "1"
    if mt_on(repo):
        try:
            mt = _mt(repo, mt_factory); info = mt.test()
            add("mt", True, "دخول المايكروتك ناجح", "RouterOS %s · %s" % (info.get("version", ""), info.get("board", "")))
            fwd, hp = mt_nat_ok(repo, mt)
            add("nat", fwd, "تحويل البورت %d ← %d موجود" % (ext_port(repo), int_port(repo)), "", "" if fwd else "اضغط «إصلاح كل المشاكل»: يضيف التحويل وقواعد الحماية")
            add("hairpin", hp, "الجوال داخل الشركة يصل بالعنوان الخارجي (Hairpin)", "", "" if hp else "اضغط «إصلاح كل المشاكل»")
        except ValueError as e:
            add("mt", False, "الدخول على المايكروتك", str(e)[:120], "تأكد من العنوان والمستخدم وكلمة المرور، وأن خدمة www-ssl مفعّلة على المايكروتك")
            add("nat", None, "تحويل البورت", "يحتاج دخول المايكروتك"); add("hairpin", None, "الـ Hairpin", "يحتاج دخول المايكروتك")
    else:
        add("mt", None, "المايكروتك", "غير مربوط: اكتب بياناته واضغط «دخول المايكروتك وفتح البورت»")
        add("nat", None, "تحويل البورت", "على الراوتر (UPnP أو يدوي)" if ext else "الوصول الخارجي غير مفعّل")
        add("hairpin", None, "الـ Hairpin", "الرمز يحمل العنوان الداخلي أولاً، لا يحتاجه الجوال داخل الشركة")
    addr = repo.setting("mobile_external", "")
    if ext and addr:
        try:
            ok, ms = (reach or extaccess.test_reach)(addr)
        except Exception:
            ok, ms = False, None
        add("net", ok, "الوصول من الإنترنت", ("%s · %sms" % (addr, ms)) if ok else addr,
            "" if ok else "بعض الراوترات لا تسمح بالفحص من داخل الشبكة، جرّب من بيانات الجوال. إن كان المايكروتك ليس عنوان الإنترنت فهناك راوتر قبله: افتح البورت عليه أيضاً")
    else:
        add("net", None, "الوصول من الإنترنت", "الوصول الخارجي غير مفعّل: داخل الشركة فقط")
    repo.set_setting("nl_last_check", _now())
    return rows


def fix_all(repo, shield=None, by="المدير", restart=None, runner=None, mt_factory=None):
    """يصلح كل ما يمكن: تشغيل الخادم، قواعد ويندوز، المايكروتك. يرجع [(الخطوة، نجح، رسالة)]."""
    out = []
    if repo.setting("mobile_enabled", "0") != "1":
        repo.set_setting("mobile_enabled", "1")
    if restart:
        err = restart(); out.append(("خادم الجوال", not err, err or "يعمل"))
    if netsys.is_windows() or runner:
        res = SH.win_apply(repo, int_port(repo), runner=runner, shield=shield, by=by)
        out.append(("جدار ويندوز", all(o for _, o, _ in res), "؛ ".join(m for _, o, m in res if not o)[:160]))
    if mt_on(repo):
        try:
            res = mt_apply(repo, factory=mt_factory); ok = all(x[1] for x in res)
            out.append(("المايكروتك", ok, "" if ok else "؛ ".join(x[2] for x in res if not x[1])[:160]))
        except ValueError as e:
            out.append(("المايكروتك", False, str(e)[:160]))
    log(repo, all(o for _, o, _ in out) if out else True, "إصلاح تلقائي: " + "، ".join("%s %s" % (n, "تم" if o else "تعذّر") for n, o, _ in out))
    return out


def connect_mikrotik(repo, shield=None, by="المدير", restart=None, runner=None, mt_factory=None):
    """زر «دخول المايكروتك وفتح البورت وتطبيق الحماية»: دخول + تحويل + حماية + جدار ويندوز + عنوان خارجي."""
    mt = _mt(repo, mt_factory); info = mt.test()
    out = [("دخول المايكروتك", True, "RouterOS %s" % info.get("version", ""))]
    repo.set_setting("shield_mt", "1")
    if repo.setting("mobile_enabled", "0") != "1":
        repo.set_setting("mobile_enabled", "1")
    if restart:
        err = restart(); out.append(("خادم الجوال", not err, err or "يعمل"))
    res = mt_apply(repo, mt); ok = all(x[1] for x in res)
    out.append(("تحويل البورت وقواعد الحماية", ok, "%d قاعدة" % len(res) if ok else "؛ ".join(x[2] for x in res if not x[1])[:160]))
    if netsys.is_windows() or runner:
        wres = SH.win_apply(repo, int_port(repo), runner=runner, shield=shield, by=by)
        out.append(("جدار ويندوز", all(o for _, o, _ in wres), "؛ ".join(m for _, o, m in wres if not o)[:160]))
    rep = extaccess.enable(repo, "manual", ext_port(repo), repo.setting("ext_ddns", ""), repo.secret("ddns_token") or "")
    out.append(("العنوان الخارجي", bool(rep.get("ok")), rep.get("address", "") or "؛ ".join(rep.get("steps", []))[:160]))
    if rep.get("public"):
        repo.set_setting("nl_last_ip", rep["public"])
    log(repo, all(o for _, o, _ in out), "دخول المايكروتك وفتح البورت %d ← %d وتطبيق الحماية" % (ext_port(repo), int_port(repo)))
    if shield:
        shield.log("port", "", "تحويل %d ← %d وقواعد الحماية على المايكروتك" % (ext_port(repo), int_port(repo)), "فُتح" if ok else "جزئياً",
                   "من شاشة ربط جوال المدير", by=by, where=["المايكروتك"])
    return out


def manual_forward(repo, shield=None, by="المدير", runner=None, public=None):
    """100.25.1: «فتحت البورت بنفسي» — البورت محوَّل يدوياً على الراوتر/المايكروتك: يحفظ العنوان الخارجي IP:البورت
    ويفتح جدار ويندوز، بلا أي تعديل على الراوتر."""
    rep = extaccess.enable(repo, "manual", ext_port(repo), repo.setting("ext_ddns", ""), repo.secret("ddns_token") or "",
                           ops={"public_ip": public} if public else None)
    out = [("العنوان الخارجي", bool(rep.get("ok")), rep.get("address", "") or "؛ ".join(rep.get("steps", []))[:160])]
    if rep.get("public"):
        repo.set_setting("nl_last_ip", rep["public"])
    if netsys.is_windows() or runner:
        res = SH.win_apply(repo, int_port(repo), runner=runner, shield=shield, by=by)
        out.append(("جدار ويندوز", all(o for _, o, _ in res), "؛ ".join(m for _, o, m in res if not o)[:160]))
    log(repo, all(o for _, o, _ in out), "تحويل يدوي: %s ← السيرفر %d" % (rep.get("address", "") or ext_port(repo), int_port(repo)))
    return out


# ------------------------------------------------------------------ سياسة جوالات الموظفين
def emp_lan_only(repo):
    return (repo.setting("emp_net", "lan") or "lan") == "lan"


def ext_exception_block(d, now=None):
    """هل لهذا الجهاز استثناء صالح للعمل من الخارج؟ ← "" مسموح، أو سبب الرفض."""
    pol = (d or {}).get("pol") or {}
    if not pol.get("xok"):
        return LAN_ONLY_MSG
    until = str(pol.get("xuntil") or "")[:10]
    if until:
        try:
            if (now or datetime.now()).date() > datetime.strptime(until, "%Y-%m-%d").date():
                return "انتهى السماح لهذا الجوال من خارج الشركة (%s)، اتصل بشبكة الشركة" % until
        except ValueError:
            pass
    return ""


def set_ext_exception(state, did, on, until=""):
    devs = state.emp_devices()
    if did not in devs:
        return False
    pol = dict(devs[did].get("pol") or {})
    pol["xok"] = bool(on); pol["xuntil"] = (until or "")[:10] if on else ""
    if on:
        pol["ext"] = True
    devs[did]["pol"] = pol; state._save_emp(devs)
    state.repo.audit("mobile", "%s السماح من خارج الشركة لجوال: %s%s" % ("تفعيل" if on else "إلغاء", devs[did].get("name", ""), (" حتى " + until) if on and until else ""))
    return True


def ext_exceptions(state):
    return [(did, d) for did, d in state.emp_devices().items() if d.get("active") and ((d.get("pol") or {}).get("xok"))]


# ------------------------------------------------------------------ الموقع GPS
def gps_exempt(repo):
    try:
        return set(int(x) for x in json.loads(repo.setting("geo_exempt", "[]") or "[]"))
    except (ValueError, TypeError):
        return set()


def gps_mode_for(repo, e):
    """وضع الموقع لهذا الموظف: off | warn | block (مع نطاق الفرع المستقل إن وُجد)."""
    if not e or e.get("id") in gps_exempt(repo):
        return "off"
    mode = repo.setting("geo_mode", "off") or "off"
    try:
        from . import workunits
        if mode == "off" and workunits.geo_for(repo, e):
            return "block"
    except Exception:
        pass
    return mode
