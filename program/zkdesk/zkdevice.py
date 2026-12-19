"""التعامل مع أجهزة البصمة: ZKTeco (افتراضياً، عبر pyzk) أو Hikvision (عبر ISAPI، انظر hikdevice.py).
كل دالة عامة هنا تفحص brand الجهاز وتُحوِّل العملية لسائق Hikvision عند الحاجة، فتبقى شاشة الأجهزة
وبقية البرنامج تنادي zkdevice.test/collect/... بلا أي تغيير بغض النظر عن ماركة الجهاز. factory للاختبار."""
import re, socket, threading, time
from datetime import datetime

_AR = re.compile("[\u0600-\u06FF\u0750-\u077F\uFB50-\uFDFF\uFE70-\uFEFF]")
_JUNK = re.compile(r"[\x00-\x1f\ufffd]")


# 100.39.1: السحب التلقائي صار يسحب عدة أجهزة بنفس الوقت (automation.sync_all). الاتصال بالجهاز وجلب السجلات بيصير
# بالتوازي، أما حفظ النتائج بالقاعدة (بصمات/موظفين جدد من الجهاز) فواحد ورا التاني حتى ما ينضاف نفس الموظف مرتين.
STORE_LOCK = threading.RLock()
PRECHECK_SEC = 3                     # فحص منفذ سريع قبل الاتصال الكامل (مهلة الجهاز 30 ثانية)


def reachable(dev, timeout=PRECHECK_SEC):
    """هل الجهاز بيرد على منفذه خلال ثواني؟ (بلا تسجيل دخول) — جهاز طافي/مقطوع بينكشف خلال 3 ثواني بدل 30."""
    try:
        socket.create_connection((str(dev["ip"]).strip(), int(dev.get("port") or 4370)), timeout=timeout).close()
        return True
    except (OSError, ValueError, KeyError):
        return False


def _is_hikvision(dev):
    return (dev.get("brand") or "zkteco").strip().lower() == "hikvision"


def _factory(dev):
    from zk import ZK
    # ترميز الاسم على جهاز البصمة: أغلب أجهزة ZKTeco العربية تخزّن الاسم بترميز Windows-1256 (بايت واحد
    # لكل حرف عربي)، لا UTF-8 الافتراضي في pyzk (يأخذ 2-3 بايت لكل حرف عربي). حقل الاسم على الجهاز محدود
    # بعدد بايتات ثابت (غالباً 24)، فبترميز UTF-8 كان الاسم العربي يُقصّ منتصفه أو يظهر مشوّهاً. cp1256
    # يسمح بسحب الاسم العربي كاملاً بلا تشويه ولا قصّ.
    # timeout=8 كان قصيراً جداً لأجهزة متصلة عبر الإنترنت (IP عام لا شبكة محلية) أو عندها مئات
    # المستخدمين/البصمات: عملية "سحب المستخدمين"/"إصلاح الأسماء المشوّهة" كانت تفشل بـ"timed out" رغم
    # أن الجهاز متصل فعلاً وعمله سليم، لمجرد أن جلب القائمة الكاملة استغرق أكثر من 8 ثوانٍ.
    return ZK(dev["ip"], port=int(dev["port"]), timeout=30, password=int(dev.get("password") or 0), force_udp=False, ommit_ping=True, encoding="cp1256")


def _fix_mojibake(nm):
    """تصحيح تلقائي لاسم عربي وصل مشوّهاً: pyzk يفكّ ترميز كل اسم بترميز واحد ثابت (cp1256 هون) بغض النظر
    عن ترميز الجهاز الفعلي — وبعض أجهزة ZKTeco الأحدث (خصوصاً أجهزة الوجه مثل SpeedFace) تخزّن الاسم
    UTF-8 فعلياً، فيطلع مشوّهاً (حروف لاتينية غريبة بدل عربي) لو فُكّ بـ cp1256. نجرّب هون إعادة تمثيل
    البايتات بالترميز الصحيح تلقائياً بدل ما يضل الاسم مشوّهاً بلا أي تدخل يدوي من المستخدم."""
    if not nm or nm.isascii():
        return nm
    # اسم UTF-8 فُكّ بـ cp1256 يظهر «عربياً» مشوّهاً (ط£ط­ظ…ط¯ بدل أحمد) لأن بايتات UTF-8 العربي (D8/D9) تقابل ط/ظ بـ cp1256،
    # فلا يكفي وجود حرف عربي للحكم بسلامته. نجرّب إعادة التفسير كـ UTF-8 بصرامة: نجاحها مع ناتج عربي دليل شبه قاطع (اسم cp1256
    # سليم لا يشكّل تسلسل UTF-8 صحيحاً).
    for enc in ("cp1256", "latin1"):
        try:
            alt = nm.encode(enc, errors="strict").decode("utf-8", errors="strict")
            if alt != nm and _AR.search(alt):
                return alt
        except Exception:
            pass
    if _AR.search(nm):
        return nm
    for enc_out, enc_in in (("cp1256", "utf-8"), ("latin1", "utf-8"), ("utf-8", "cp1256")):
        try:
            alt = nm.encode(enc_out, errors="strict").decode(enc_in, errors="strict")
            if _AR.search(alt):
                return alt
        except Exception:
            continue
    return nm


def _is_dahua(dev):
    return (dev.get("brand") or "").strip().lower() == "dahua"


DAHUA_ONLY_DOORS = "أجهزة Dahua مدعومة حالياً لفتح الأبواب فقط: استخدم صفحة «الأبواب والتحكم بالدخول»."


def _conn(dev, factory=None):
    if _is_dahua(dev) and factory is None:
        raise RuntimeError(DAHUA_ONLY_DOORS)
    return (factory or _factory)(dev).connect()


def _bye(c):
    try:
        c.enable_device()
    except Exception:
        pass
    try:
        c.disconnect()
    except Exception:
        pass


def test(dev, factory=None):
    """يرجع قائمة خطوات [(الاسم, نجح؟, الرسالة)]."""
    if _is_hikvision(dev):
        from . import hikdevice
        return hikdevice.test(dev, factory)
    if _is_dahua(dev) and factory is None:
        from . import doors
        return doors.test(dev)
    steps = []
    t = time.time()
    if factory is None:
        try:
            socket.create_connection((dev["ip"], int(dev["port"])), timeout=4).close()
            steps.append(("الوصول للشبكة", True, "المنفذ %s على %s مفتوح (%d ms)" % (dev["port"], dev["ip"], (time.time() - t) * 1000)))
        except Exception as e:
            steps.append(("الوصول للشبكة", False, "لا يمكن الوصول إلى %s:%s (%s). تحقق من الـ IP والكابل وأن الجهاز على نفس الشبكة." % (dev["ip"], dev["port"], e.__class__.__name__)))
            return steps
    c = None
    try:
        c = _conn(dev, factory)
        steps.append(("الاتصال بالجهاز", True, "تم الاتصال بنجاح"))
        info = []
        for label, fn in (("الاسم", "get_device_name"), ("السيريال", "get_serialnumber"), ("الفيرموير", "get_firmware_version")):
            try:
                info.append("%s: %s" % (label, getattr(c, fn)()))
            except Exception:
                pass
        steps.append(("معلومات الجهاز", bool(info), " | ".join(info) or "تعذّرت قراءة المعلومات"))
        try:
            dt = c.get_time(); diff = int(abs((datetime.now() - dt).total_seconds()))
            steps.append(("ساعة الجهاز", diff < 120, "فرق %d ثانية عن الكمبيوتر%s" % (diff, "" if diff < 120 else " اضغط «ضبط الوقت»")))
        except Exception as e:
            steps.append(("ساعة الجهاز", False, "تعذّرت قراءة الوقت: %s" % e))
    except Exception as e:
        hint = " (غالباً كلمة سر الاتصال خاطئة)" if "uth" in str(e) else ""
        steps.append(("الاتصال بالجهاز", False, "تعذّر: %s%s" % (e, hint)))
    finally:
        if c:
            _bye(c)
    return steps


def device_name(dev, factory=None):
    """يسحب اسم الجهاز كما هو مضبوط عليه نفسه عبر get_device_name()، لتعبئة حقل الاسم تلقائياً بدل الكتابة
    اليدوية. يرجع None لو تعذّر الاتصال أو ما كان في اسم."""
    c = None
    try:
        c = _conn(dev, factory)
        nm = _fix_mojibake((c.get_device_name() or "").strip())
        return nm or None
    except Exception:
        return None
    finally:
        if c:
            _bye(c)


def clean_name(raw):
    """اسم المستخدم كما وصل من الجهاز بعد التنظيف. يرجع (الاسم، سليم؟): الاسم المكوّن كله من علامات استفهام أو رموز
    تالفة يعني أن الجهاز نفسه خزّنه تالفاً (الجهاز لا يدعم العربي)، فلا يُحفظ ولا يستبدل اسماً سليماً موجوداً."""
    nm = _JUNK.sub("", _fix_mojibake((raw or "").strip())).strip()
    if nm and not re.sub(r"[?؟\s._-]", "", nm):
        return "", False
    return nm, True


def upsert_users(repo, users, overwrite=False, max_emp=0, name_lang="auto", report=None):
    """name_lang: 'auto' (يكشف اللغة حسب أحرف الاسم)، أو 'ar'/'en' لفرض حقل الاسم. report: قاموس اختياري يُملأ بتفاصيل
    ما لم يُسحب (failed: [(رقم، سبب)]، bad_names: [رقم]) حتى لا يضيع موظف بصمت."""
    new = upd = skipped = 0
    rep = report if report is not None else {}
    rep.setdefault("failed", []); rep.setdefault("bad_names", [])
    have = {e["code"]: e for e in repo.employees_unscoped(False)}
    blocked = repo.deleted_codes()                  # موظفون حُذفوا نهائياً من البرنامج: لا يُعادون من الجهاز
    for u in users:
        code = str(u.user_id).strip()
        if not code or code in blocked:
            continue
        try:
            nm, ok = clean_name(u.name)
            if not ok:
                rep["bad_names"].append(code)
            col = {"ar": "name_ar", "en": "name_en"}.get(name_lang) or ("name_ar" if _AR.search(nm) else "name_en")
            card = str(u.card) if getattr(u, "card", 0) else ""
            e = have.get(code)
            if e is None:
                if max_emp and len(have) >= max_emp:
                    skipped += 1; continue
                kw = {col: nm} if nm else {}
                eid = repo.add_employee(code=code, **kw, card_no=card, device_uid=int(u.uid or 0))
                have[code] = {"id": eid, "code": code}; new += 1
            else:
                kw = {"device_uid": int(u.uid or 0)} if int(u.uid or 0) > 0 else {}   # Hikvision لا يُرجع uid (0): لا نمسح الموجود
                if nm and (overwrite or not (e.get("name_ar") or e.get("name_en"))):
                    kw[col] = nm
                if card and (overwrite or not e.get("card_no")):
                    kw["card_no"] = card
                # 100.29.2: لا كتابة إن لم يتغيّر شيء — كل سحب (كل 30 دقيقة لكل جهاز) كان يكتب كل الموظفين من جديد
                # (500 موظف = 500 أمر UPDATE + 500 حفظ على القرص/السيرفر) حتى بلا أي تغيير. العدّاد كما كان.
                if any(e.get(k) != v for k, v in kw.items()):
                    repo.update_employee(e["id"], **kw); e.update(kw)       # تكرار نفس الرقم بقائمة الجهاز يقارن بالقيمة الجديدة
                upd += 1
        except Exception as ex:                       # موظف واحد فاشل لا يوقف الباقين
            rep["failed"].append((code, str(ex)[:80]))
    return new, upd, skipped


def ensure_from_punches(repo, rows, max_emp=0):
    """أي رقم ظهر بالبصمات ولا موظف له (الجهاز لم يُرجع قائمة المستخدمين أو أرجعها ناقصة) يُنشأ له موظف باسم «موظف رقم X»
    حتى يظهر بصفحة الموظفين وتُحتسب بصماته، ويُعدَّل اسمه لاحقاً. يرجع (المنشأ، المتجاوَز بسبب حد الترخيص)."""
    have = {e["code"] for e in repo.employees_unscoped(False)} | repo.deleted_codes()
    made = skipped = 0
    for code in sorted({str(r[0]).strip() for r in rows if str(r[0]).strip()}):
        if code in have:
            continue
        if max_emp and len(have) >= max_emp:
            skipped += 1; continue
        try:
            repo.add_employee(code=code, name_ar="موظف رقم %s" % code)
            have.add(code); made += 1
        except Exception:
            pass
    return made, skipped


def store_punches(repo, dev, rows):
    """يخزّن سجلات البصمة حسب الغرض المضبوط على الجهاز (punch_mode):
    'attendance' (افتراضي) تُحفظ بجدول الحضور العادي وتدخل بحساب الدوام والرواتب كالمعتاد.
    'door' (فتح أبواب فقط) لا تُحتسب حضوراً أبداً — لو احتُسبت كانت ستُفسِد حساب الحضور والرواتب (أول/آخر
    بصمة باليوم)، فتُسجَّل فقط بسجل التدقيق لإبقاء أثر لها بلا التأثير على الحسابات.
    بصمات الموظفين المحذوفين نهائياً (repo.deleted_codes) لا تُخزَّن أبداً حتى لا يرجعوا للتقارير."""
    blocked = repo.deleted_codes()
    if blocked:
        rows = [r for r in rows if str(r[0]).strip() not in blocked]
    if (dev.get("punch_mode") or "attendance") == "door":
        who = "جهاز: %s" % (dev.get("name") or dev.get("ip") or "")
        # 100.37.1: جهاز ZKTeco بيرجّع كل سجله المخزّن مع كل سحب — كانت كل فتحة باب تنكتب بسجل التدقيق من جديد
        # كل مرة (السجل بيكبر بلا حد والسحب بيبطأ). بنسجّل بس الأحدث من آخر حركة سجّلناها لهالجهاز.
        key = "door_hw_%s" % dev.get("id")
        hw = str(repo.setting(key, "") or "")
        fresh = sorted((r for r in rows if str(r[1]) > hw), key=lambda r: str(r[1]))
        for code, ts, status, punch in fresh:
            repo.audit(who, "فتح باب: الموظف رقم %s الساعة %s" % (code, ts))
        if fresh:
            repo.set_setting(key, str(fresh[-1][1]))
        return {"door": True, "count": len(fresh)}
    from . import punchkinds as PK
    if not _is_hikvision(dev):                          # Hikvision يرسل الحالة بالاسم (تُحوَّل في hikdevice)، فلا ربط أرقام
        tr = PK.translator(repo)
        rows = [(c, t, s, tr(p)) for c, t, s, p in rows]
    got = []
    new = repo.add_punches(dev["id"], rows, stats=got)
    return {"door": False, "new": new, "kinds": PK.count_kinds(got)}


def collect(repo, dev, max_emp=0, factory=None):
    """سحب سجلات الحضور والمستخدمين وحفظها."""
    if factory is None and not reachable(dev):
        from .i18n import T
        raise ConnectionError(T("الجهاز لا يستجيب على %s:%s (فحص سريع %d ثوانٍ). تأكد أنه يعمل ومتصل بالشبكة")
                              % (dev.get("ip"), dev.get("port") or 4370, PRECHECK_SEC))
    if _is_hikvision(dev):
        from . import hikdevice
        return hikdevice.collect(repo, dev, max_emp, factory)
    t0 = time.time(); c = None
    try:
        c = _conn(dev, factory)
        users = c.get_users() or []
        atts = c.get_attendance() or []
        try:
            serial = c.get_serialnumber() or ""
        except Exception:
            serial = ""
    finally:
        if c:
            _bye(c)
    rows = [(str(a.user_id), a.timestamp.strftime("%Y-%m-%d %H:%M:%S"), a.status, a.punch) for a in atts if getattr(a, "timestamp", None)]
    with STORE_LOCK:
        pr = store_punches(repo, dev, rows)
        rep = {}
        nu, uu, sk = upsert_users(repo, users, False, max_emp, dev.get("name_lang") or "auto", rep)
        made, sk2 = ensure_from_punches(repo, rows, max_emp)
        nu += made; sk += sk2
        repo.mark_synced(dev["id"], serial)
    secs = round(time.time() - t0, 1)
    if pr["door"]:
        return {"door": True, "count": pr["count"], "users": len(users), "new_users": nu, "skipped": sk, "seconds": secs}
    return {"door": False, "new": pr["new"], "kinds": pr.get("kinds", {}), "total": len(rows), "users": len(users), "new_users": nu, "skipped": sk, "seconds": secs,
            "failed": rep["failed"], "bad_names": rep["bad_names"], "from_punches": made}


def pull_users(repo, dev, overwrite=False, max_emp=0, factory=None, name_lang=None):
    """name_lang: تمرير 'ar'/'en' هون يفرض لغة السحب لهذه العملية بالذات بغض النظر عن إعداد الجهاز
    المحفوظ (مستخدمة بزر "إصلاح الأسماء المشوّهة" — DevicesPage.on_fix_names — لإجبار إعادة كتابة الاسم
    بالعربي حتى لو تعطّل تصنيف اللغة التلقائي سابقاً وأنتج أسماء مشوّهة/علامات استفهام محفوظة بقاعدة البيانات)."""
    if _is_hikvision(dev):
        from . import hikdevice
        return hikdevice.pull_users(repo, dev, overwrite, max_emp, factory)
    c = None
    try:
        c = _conn(dev, factory); users = c.get_users() or []
    finally:
        if c:
            _bye(c)
    rep = {}
    new, upd, sk = upsert_users(repo, users, overwrite, max_emp, name_lang or (dev.get("name_lang") or "auto"), rep)
    return {"total": len(users), "new": new, "updated": upd, "skipped": sk, "failed": rep["failed"], "bad_names": rep["bad_names"]}


NAME_MAX = 24  # أقصى عدد أحرف يقبله حقل الاسم على جهاز البصمة (بترميز cp1256 بايت واحد لكل حرف)


def push_users(repo, dev, factory=None, codes=None):
    """يرسل الموظفين النشطين (رقم+اسم+بطاقة)، أو المحدَّدين فقط إن مُرِّرت codes (قائمة أرقام موظفين). البصمات نفسها تُسجَّل على الجهاز."""
    if _is_hikvision(dev):
        from . import hikdevice
        return hikdevice.push_users(repo, dev, factory, codes)
    emps, sent, skipped, truncated, c = repo.employees(), 0, [], [], None
    if codes is not None:
        keep = {str(x) for x in codes}; emps = [e for e in emps if e["code"] in keep]
    try:
        c = _conn(dev, factory)
        try:                                               # 100.32.1: نحافظ على صلاحية المدير وكلمة مرور الجهاز للمسجّلين أصلاً
            have = {int(u.uid): u for u in (c.get_users() or [])}
        except Exception:
            have = {}
        byc = {str(getattr(u, "user_id", "") or "").strip(): k for k, u in have.items()}
        for e in emps:
            # 100.39.1: موظف مسجّل أصلاً على الجهاز برقمه (من لوحة الجهاز) ياخد رقمه الداخلي هناك — قبل كان ينضاف نسخة ثانية
            uid = byc.get(str(e["code"]).strip()) or int(e.get("device_uid") or 0) or (int(e["code"]) if str(e["code"]).isdigit() and int(e["code"]) <= 65535 else 0)
            if not (0 < uid <= 65535):                     # رقم الموظف لا يصلح للجهاز: يُعطى رقم بصمة تسلسلي ويُحفظ بملفه
                uid = repo.next_device_uid()
                if not uid:
                    skipped.append(e["code"]); continue
            if int(e.get("device_uid") or 0) != uid:
                repo.update_employee(e["id"], device_uid=uid)
            card = int(e["card_no"]) if str(e.get("card_no", "")).isdigit() and int(e["card_no"]) <= CARD_MAX else 0
            # الاسم العربي هو الأساس بهالبرنامج (موظفونا كلهم بالعربي) — نفضّله دائماً على الإنجليزي لو
            # موجودين الاثنين معاً بملف الموظف، بدل العكس كما كان سابقاً.
            full = e.get("name_ar") or e.get("name_en") or e["code"]
            if len(full) > NAME_MAX:
                truncated.append("%s (%s)" % (full, e["code"]))
            old = have.get(uid)
            same = old is not None and str(getattr(old, "user_id", "")) == str(e["code"])
            c.set_user(uid=uid, name=full[:NAME_MAX], privilege=int(getattr(old, "privilege", 0) or 0) if same else 0,
                       password=(getattr(old, "password", "") or "") if same else "", group_id=(getattr(old, "group_id", "") or "") if same else "",
                       user_id=e["code"], card=card)
            sent += 1
    finally:
        if c:
            _bye(c)
    return {"sent": sent, "skipped": skipped, "truncated": truncated}


def delete_users(dev, emps, factory=None):
    """يحذف من جهاز البصمة نفسه (مع قوالب بصماتهم) موظفين حُذفوا من البرنامج. emps: [{code, device_uid}].
    يرجع {"deleted": عدد، "failed": [(رقم، سبب)]}."""
    if _is_hikvision(dev):
        from . import hikdevice
        return hikdevice.delete_users(dev, emps, factory)
    done, failed, c = 0, [], None
    try:
        c = _conn(dev, factory)
        # الرقم الداخلي (uid) يُؤخذ من قائمة مستخدمي الجهاز نفسه حسب رقم الموظف (user_id) — لا من ملف الموظف —
        # حتى لا يُحذف شخص آخر لو اختلف الترقيم بين البرنامج والجهاز.
        on_dev = {str(u.user_id).strip(): int(u.uid) for u in (c.get_users() or [])}
        for e in emps:
            code = str(e.get("code") or "").strip()
            uid = on_dev.get(code)
            if not uid:
                continue                               # غير مسجّل على هذا الجهاز أصلاً
            try:
                c.delete_user(uid=uid); done += 1
            except Exception as ex:
                failed.append((code, str(ex)[:80]))
    finally:
        if c:
            _bye(c)
    return {"deleted": done, "failed": failed}


FACE_ID = 50          # رقم «الإصبع» الذي يمثّل الوجه بملف الموظف وبقوالب ZKTeco (قالب الوجه يُخزَّن برقم 50)
# 100.39.1: رقم أمر بدء تسجيل الوجه. أجهزة ZKTeco الحديثة (SpeedFace/iFace/MB) بتفتح شاشة تسجيل الوجه بالرقم 111
# (StartEnrollEx(..., 111) بالـ SDK الرسمي)، وبعض الفيرموير القديم بيقبل 50. قبل كان البرنامج يبعث 50 بس، فكثير من
# أجهزة الوجه كانت تقبل الأمر وما تفتح شاشة الوجه أو ترفضه. هلق منجرّب 111 أولاً وبعدين 50.
FACE_ENROLL_IDS = (111, 50)
CARD_MAX = 4294967295  # حقل الكارت على أجهزة ZKTeco رقم 32-بت

_BUSY = set()          # 100.39.1: جهاز عليه تسجيل شغّال — ما منفتح تسجيل ثاني عليه بنفس الوقت (كان يلخبط الجهاز)


def _busy_key(dev):
    return "%s:%s" % (dev.get("ip"), dev.get("port"))


def _friendly(ex):
    """رسالة مفهومة بدل نص الخطأ الإنجليزي الخام من مكتبة الجهاز."""
    s = str(ex or "")
    low = s.lower()
    if isinstance(ex, (socket.timeout, TimeoutError)) or "timed out" in low or "timeout" in low:
        return "لم يستجب الجهاز في الوقت المحدد، تأكد أنه يعمل ومتصل بالشبكة، وأن الموظف وقف عنده خلال دقيقة."
    if "cant enroll" in low or "can't enroll" in low:
        return "رفض الجهاز فتح وضع التسجيل؛ غالباً هذا الإصبع مسجّل مسبقاً، أو الجهاز في قائمة الإعدادات حالياً. أغلق قوائم الجهاز وحاول مرة أخرى."
    if "unauth" in low or "password" in low and "connect" in low:
        return "كلمة مرور الاتصال بالجهاز غير صحيحة. صحّحها من «تعديل الجهاز»."
    if "refused" in low or "unreachable" in low or "no route" in low or "can't reach" in low:
        return "تعذّر الوصول إلى الجهاز: تأكد من العنوان والمنفذ وأن الجهاز يعمل."
    return s or "خطأ غير معروف"


def _pick_uid(repo, emp, users):
    """100.39.1: رقم الموظف الداخلي (uid) على الجهاز. لو الموظف مسجّل أصلاً على الجهاز برقمه (مثلاً انضاف من لوحة
    الجهاز) منستعمل رقمه هناك — قبل كان البرنامج يضيفه مرة ثانية برقم داخلي ثاني، فيصير عنده مستخدمين على الجهاز
    بنفس الرقم والبصمة تنسجّل على النسخة الجديدة. يرجع (uid، رسالة خطأ أو None)."""
    code = str(emp["code"])
    for u in users:
        if str(getattr(u, "user_id", "") or "").strip() == code:
            return int(u.uid), None
    uid = int(emp.get("device_uid") or 0) or (int(code) if code.isdigit() and 0 < int(code) <= 65535 else 0) or (repo.next_device_uid() or 0)
    if not 0 < uid <= 65535:
        return 0, "لا يوجد رقم بصمة حر على الجهاز (امتلأ المدى 1-65535)."
    other = next((u for u in users if int(u.uid) == uid), None)
    if other is not None:
        return 0, "الرقم %d على الجهاز محجوز لمستخدم آخر (%s). غيّر «رقم الجهاز» للموظف." % (uid, other.user_id)
    return uid, None


def _ensure_user(c, uid, emp, old=None, password=None):
    """يضيف الموظف على الجهاز (أو يحدّثه) ويحافظ على صلاحية المدير وكلمة المرور والكارت الموجودين."""
    code = str(emp["code"])
    full = emp.get("name_ar") or emp.get("name_en") or code
    card = int(emp["card_no"]) if str(emp.get("card_no") or "").isdigit() and int(emp["card_no"]) <= CARD_MAX else int(getattr(old, "card", 0) or 0)
    pw = (getattr(old, "password", "") or "") if password is None else password
    c.set_user(uid=uid, name=full[:NAME_MAX], privilege=int(getattr(old, "privilege", 0) or 0), password=pw,
               group_id=getattr(old, "group_id", "") or "", user_id=code, card=card)


def enroll_user(dev, uid, factory=None):
    """يفتح وضع تسجيل بصمة جديدة على الجهاز مباشرة من البرنامج (بدل الوقوف عند لوحة الجهاز والدخول
    لقائمة "مستخدم جديد" يدوياً). تحظر حتى ينتهي الجهاز (نجاحاً أو مهلة)، لذا تُستدعى من خيط خلفية."""
    if _is_hikvision(dev):
        return {"ok": False, "msg": "لأجهزة Hikvision سجّل البصمة من أيقونة الإصبع جنب الموظف بجدول «موظفو الجهاز»."}
    key = _busy_key(dev)
    if key in _BUSY:
        return {"ok": False, "msg": "توجد عملية تسجيل جارية الآن على هذا الجهاز، انتظر انتهاءها ثم حاول مجدداً."}
    _BUSY.add(key); c = None
    try:
        c = _conn(dev, factory)
        ok = c.enroll_user(uid=uid)
        return {"ok": bool(ok)}
    except Exception as e:
        return {"ok": False, "msg": _friendly(e)}
    finally:
        if c:
            _back_to_verify(c); _bye(c)
        _BUSY.discard(key)


def _has_template(c, uid, finger):
    """هل الإصبع هاد مسجّل للموظف؟ True/False، أو None لو الجهاز ما بيجاوب."""
    f = getattr(c, "get_user_template", None)
    if f is None:
        return None
    try:
        t = f(uid=uid, temp_id=finger)
        return bool(t) and bool(getattr(t, "template", b"") or getattr(t, "size", 0))
    except Exception:
        return None


def _enroll_employee_impl(repo, dev, emp, finger=0, factory=None, replace=False):
    """تسجيل بصمة إصبع محدد (0-4 اليمنى إبهام→خنصر، 5-9 اليسرى) أو الوجه (FACE_ID) لموظف من ملفه: يتأكد أن الموظف
    موجود على الجهاز (وإلا يُضيفه)، ثم يفتح على شاشة الجهاز وضع التسجيل. يحظر حتى يُنهي الموظف التسجيل أو تنتهي المهلة،
    فتُستدعى من خيط خلفية. replace=True: الإصبع/الوجه مسجّل أصلاً والمطلوب استبداله.
    يرجع {ok, msg, uid} + exists=True لو الإصبع مسجّل وما طُلب الاستبدال، أو unknown=True لو ما قدرنا نتأكد."""
    if _is_hikvision(dev):
        from . import hikdevice
        return hikdevice.enroll_employee(repo, dev, emp, finger, factory)
    finger = int(finger)
    if not (0 <= finger <= 9 or finger == FACE_ID):
        return {"ok": False, "msg": "رقم الإصبع غير صالح"}
    code = str(emp["code"])
    key = _busy_key(dev)
    if key in _BUSY:
        return {"ok": False, "msg": "توجد عملية تسجيل جارية الآن على هذا الجهاز، انتظر انتهاءها ثم حاول مجدداً."}
    _BUSY.add(key); c = None; uid = 0
    try:
        c = _conn(dev, factory)
        users = c.get_users() or []
        uid, err = _pick_uid(repo, emp, users)
        if err:
            return {"ok": False, "msg": err}
        old = next((u for u in users if int(u.uid) == uid), None)
        if old is None:
            _ensure_user(c, uid, emp)
        if finger == FACE_ID:
            ok = _enroll_face(c, uid, code, replace=replace)
        else:
            if _has_template(c, uid, finger):
                if not replace:            # الجهاز بيرفض يسجّل فوق إصبع مسجّل — منسأل المستخدم قبل ما نمسح القديم
                    return {"ok": False, "exists": True, "uid": uid, "msg": "هذا الإصبع مسجّل مسبقاً للموظف على الجهاز."}
                try:
                    c.delete_user_template(uid=uid, temp_id=finger)
                except Exception:
                    pass
            ok = bool(c.enroll_user(uid=uid, temp_id=finger, user_id=code))
    except Exception as e:
        return {"ok": False, "msg": _friendly(e)}
    finally:
        if c:
            _back_to_verify(c); _bye(c)
        _BUSY.discard(key)
    if ok and int(emp.get("device_uid") or 0) != uid:
        try:
            repo.update_employee(emp["id"], device_uid=uid)
        except Exception:
            pass
    hint = (" إذا وقف الموظف أمام الكاميرا ولم يظهر بعد، اسحب المستخدمين للتأكد. عاد الجهاز إلى وضع البصم العادي، ولم تُحذف البصمة السابقة."
            if finger == FACE_ID else "")
    if ok is None:
        return {"ok": False, "unknown": True, "uid": uid,
                "msg": "الجهاز لا يُرجع عدد الوجوه (أو أن الوجه كان مسجّلاً واستُبدل)، لذلك تعذّر التأكد من تسجيل الوجه. جرّب البصم بالوجه للتأكد." + hint}
    return {"ok": ok, "uid": uid, "msg": "" if ok else "لم تصل بصمة خلال المهلة (دقيقة)، أو أُلغي التسجيل على الجهاز." + hint}


def _back_to_verify(c):
    """100.32.0: بعد أي تسجيل (نجح أو فشل أو انقطع) يرجع الجهاز لوضع البصم العادي. قبل هيك لو انقطع تسجيل الوجه بالنص
    كان الجهاز يضل عالق بوضع التسجيل فما تفتح لا البصمة ولا الوجه لحد ما يطفي ويشتغل."""
    for fn in ("cancel_capture", "verify_user", "reg_event"):
        try:
            f = getattr(c, fn, None)
            if f:
                f(0) if fn == "reg_event" else f()
        except Exception:
            pass


def _face_count(c):
    try:
        c.read_sizes(); return int(getattr(c, "faces", 0) or 0)
    except Exception:
        return None


def _enroll_face(c, uid, code, wait=60, step=3.0, sleep=None, replace=False):
    """100.32.0: تسجيل الوجه بطريقة خاصة — دالة pyzk للتسجيل مصمّمة للإصبع (تستنى 3 لمسات) فكانت تتلخبط مع الوجه
    وتقطع الاتصال والجهاز بوضع التسجيل. هون نبعث أمر بدء تسجيل الوجه فقط، فتفتح على الجهاز شاشة «انظر للكاميرا»، ثم نراقب
    عدد الوجوه المسجّلة على الجهاز حتى يزيد (نجاح) أو تنتهي المهلة. تسجيل الوجه لا يمس قوالب الأصابع.
    replace=True (وجه مسجّل أصلاً): العدد ما بيزيد عند الاستبدال، فبنرجع None (ما منقدر نتأكد) بدل «فشل»."""
    import time
    from struct import pack
    send = getattr(c, "_ZK__send_command", None)
    if send is None:                                     # كائن بديل (اختبارات/أجهزة أخرى): الطريق العادي
        return bool(c.enroll_user(uid=uid, temp_id=FACE_ID, user_id=code))
    from zk import const
    before = _face_count(c)
    started = False
    for fid in FACE_ENROLL_IDS:
        try:
            c.cancel_capture()
        except Exception:
            pass
        r = send(const.CMD_STARTENROLL, pack("<24sbb", str(code).encode(), fid, 1))
        if (r or {}).get("status"):
            started = True; break
    if not started:
        raise RuntimeError("رفض الجهاز فتح شاشة تسجيل الوجه، وغالباً لا يدعم هذا الطراز تسجيل الوجه عن بُعد. سجّل الوجه من الجهاز ثم اسحب المستخدمين.")
    t0 = time.time(); sleep = sleep or time.sleep
    while time.time() - t0 < wait:
        sleep(step)
        n = _face_count(c)
        if before is not None and n is not None and n > before:
            return True
    return None if (before is None or replace) else False   # 100.32.1: الجهاز ما بيعطي عدد الوجوه = ما منقدر نتأكد (مش فشل)


def read_methods(dev, factory=None):
    """100.32.0: طرق الدخول المسجّلة لكل موظف على الجهاز: عدد الأصابع (وأرقامها)، كلمة مرور، كارت — مع قدرات الجهاز
    (عدد الوجوه المسجّلة وسعتها). يرجع {"users": {رقم الموظف: {"fingers": n, "fids": [...], "pw": bool, "card": bool}}, "caps": {...}}."""
    if _is_hikvision(dev):
        return {"ok": False, "msg": "قراءة طرق الدخول غير مدعومة لأجهزة Hikvision من البرنامج."}
    c = None
    try:
        c = _conn(dev, factory)
        users = c.get_users() or []
        try:
            temps = c.get_templates() or []
        except Exception:
            temps = []
        per = {}
        for t in temps:
            u_ = int(getattr(t, "uid", 0) or 0); f_ = int(getattr(t, "fid", -1) if getattr(t, "fid", None) is not None else -1)
            per.setdefault(u_, set()).add(f_)
        caps = {}
        try:
            c.read_sizes()
            caps = {"faces": int(getattr(c, "faces", 0) or 0), "faces_cap": int(getattr(c, "faces_cap", 0) or 0),
                    "fingers_cap": int(getattr(c, "fingers_cap", 0) or 0), "users_cap": int(getattr(c, "users_cap", 0) or 0)}
        except Exception:
            pass
        out = {}
        for u in users:
            code = str(getattr(u, "user_id", "") or "").strip()
            if code:
                fs = per.get(int(u.uid), set())
                out[code] = {"fingers": len(fs), "fids": sorted(f for f in fs if 0 <= f <= 9),
                             "pw": bool(str(getattr(u, "password", "") or "").strip()), "card": bool(int(getattr(u, "card", 0) or 0))}
        return {"ok": True, "users": out, "caps": caps}
    except Exception as e:
        return {"ok": False, "msg": _friendly(e)}
    finally:
        if c:
            _bye(c)


def _set_device_password_impl(repo, dev, emp, password, factory=None):
    """تعيين (أو إزالة بإرسال فارغ) كلمة مرور الموظف على الجهاز ليدخل بها بدل البصمة: الموظف بيكتب رقمه على لوحة الجهاز
    وبعدين الجهاز بيطلب منه كلمة المرور. أجهزة ZKTeco تقبل أرقاماً فقط حتى 8 خانات. تُنشأ المستخدم على الجهاز إن لم يكن
    موجوداً، وتُحفظ بقية بياناته كما هي. لا تُخزَّن الكلمة بالبرنامج ولا تُسجَّل بالتدقيق."""
    pw = str(password or "").strip()
    if pw and not (pw.isdigit() and len(pw) <= 8):
        return {"ok": False, "msg": "كلمة مرور الجهاز أرقام فقط وبحد أقصى 8 خانات."}
    if _is_hikvision(dev):
        from . import hikdevice
        return hikdevice.set_password(dev, emp, pw, factory)
    c = None
    try:
        c = _conn(dev, factory)
        users = c.get_users() or []
        uid, err = _pick_uid(repo, emp, users)
        if err:
            return {"ok": False, "msg": err}
        _ensure_user(c, uid, emp, next((u for u in users if int(u.uid) == uid), None), password=pw)
    except Exception as e:
        return {"ok": False, "msg": _friendly(e)}
    finally:
        if c:
            _bye(c)
    if int(emp.get("device_uid") or 0) != uid:
        try:
            repo.update_employee(emp["id"], device_uid=uid)
        except Exception:
            pass
    return {"ok": True, "uid": uid, "cleared": not pw}


def _set_device_card_impl(repo, dev, emp, factory=None):
    """100.32.1: إرسال رقم الكارت لموظف واحد — بدون ما تنمسح كلمة مرور الجهاز أو صلاحية المدير.
    100.39.1: يرجع {ok, msg} واضحة، ويرفض رقم أكبر من اللي بيتسع له الجهاز (كان يطلع خطأ برمجي)."""
    card = str(emp.get("card_no") or "").strip()
    if card and not card.isdigit():
        return {"ok": False, "sent": 0, "msg": "رقم الكارت أرقام فقط."}
    if _is_hikvision(dev):
        from . import hikdevice
        return hikdevice.set_card(dev, emp, card, factory)
    if card and int(card) > CARD_MAX:
        return {"ok": False, "sent": 0, "msg": "رقم البطاقة أطول مما يقبله الجهاز (أكبر رقم %d)." % CARD_MAX}
    try:
        res = push_users(repo, dev, factory, [emp["code"]])
    except Exception as e:
        return {"ok": False, "sent": 0, "msg": _friendly(e)}
    res["ok"] = bool(res.get("sent"))
    if not res["ok"]:
        res["msg"] = "الموظف ليس له رقم بصمة صالح على الجهاز."
    return res


def capture_card(dev, wait=30, factory=None):
    """100.39.1: قراءة رقم الكارت من قارئ الجهاز نفسه: الجهاز بيستنى الموظف يقرّب كارته ويرجّع رقمه.
    مدعومة لأجهزة Hikvision. بروتوكول ZKTeco ما فيه أمر لقراءة الكارت عن بعد، فبنرجع رسالة واضحة."""
    if _is_hikvision(dev):
        from . import hikdevice
        return hikdevice.capture_card(dev, wait, factory)
    return {"ok": False, "unsupported": True, "msg": "أجهزة ZKTeco لا تسمح بقراءة البطاقة عن بُعد. اكتب الرقم المطبوع على البطاقة، أو امسحها بقارئ بطاقات USB."}


def set_time(dev, factory=None):
    if _is_hikvision(dev):
        from . import hikdevice
        return hikdevice.set_time(dev, factory)
    c = None
    try:
        c = _conn(dev, factory); c.set_time(datetime.now())
    finally:
        if c:
            _bye(c)


# ---------------------------------------------------------------- 100.41.0: تسجيل الوجه/الإصبع/الكارت/كلمة المرور بسجل التعديلات
FINGERS = ("إبهام يمين", "سبابة يمين", "وسطى يمين", "بنصر يمين", "خنصر يمين", "إبهام يسار", "سبابة يسار", "وسطى يسار", "بنصر يسار", "خنصر يسار")


def _log_dev(repo, dev, emp, what, new, old=""):
    try:
        repo.log_change("", "device", int((dev or {}).get("id") or 0), int((emp or {}).get("id") or 0),
                        "%s · %s" % (what, (dev or {}).get("name") or (dev or {}).get("ip") or ""), old, new)
    except Exception:
        pass


def enroll_employee(repo, dev, emp, finger=0, factory=None, replace=False):
    res = _enroll_employee_impl(repo, dev, emp, finger, factory, replace)
    if (res or {}).get("ok"):
        f = int(finger)
        _log_dev(repo, dev, emp, "تسجيل وجه" if f == FACE_ID else "تسجيل بصمة %s" % (FINGERS[f] if 0 <= f <= 9 else f), "مسجّل", "مسجّل (استبدال)" if replace else "")
    return res


enroll_employee.__doc__ = _enroll_employee_impl.__doc__


def set_device_password(repo, dev, emp, password, factory=None):
    """كلمة المرور نفسها ما بتنسجّل بأي مكان — بس إنها انعيّنت أو انشالت."""
    res = _set_device_password_impl(repo, dev, emp, password, factory)
    if (res or {}).get("ok"):
        _log_dev(repo, dev, emp, "كلمة مرور الجهاز", "انشالت" if res.get("cleared") else "انعيّنت")
    return res


def set_device_card(repo, dev, emp, factory=None):
    res = _set_device_card_impl(repo, dev, emp, factory)
    if (res or {}).get("ok"):
        _log_dev(repo, dev, emp, "كارت الجهاز", str(emp.get("card_no") or "") or "بلا كارت")
    return res
