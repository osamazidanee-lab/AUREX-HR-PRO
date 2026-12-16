"""100.30.1 (R4): سلسلة مفتاحية لسجل التدقيق.

كان سجل التدقيق جدولاً عادياً: من يملك الكتابة بالقاعدة (حساب SQL المشترك) يعدّل أو يحذف أو يضيف أسطراً بلا أثر.
الآن كل سطر جديد يحمل:
  prev = بصمة آخر سطر موقّع قبله ("GENESIS" لأول سطر)
  mac  = HMAC-SHA256(مفتاح مشتق من مفتاح القاعدة الرئيسي عبر HKDF، "AUD1|prev|ts|usr|what")
فتعديل سطر، أو إضافة سطر بلا المفتاح، أو حذف سطر من وسط السلسلة يظهر في الفحص (health / verify).

التوافق: الأسطر القديمة (قبل التحديث، mac فارغ) تبقى كما هي وتُعدّ «قديمة غير موقّعة» ولا تُعتبر كسراً. الأسطر غير
الموقّعة بعد بدء السلسلة (أجهزة فرعية لم تُحدَّث بعد، أو إدخال مباشر بالقاعدة) تُعدّ وتُعرض كتحذير منفصل.
عدة أجهزة تكتب بنفس اللحظة قد تربط سطرين بنفس prev (تفرّع) — هذا مقبول: الشرط أن يشير prev لسطر موقّع موجود.
حدود معروفة: من يملك مفتاح القاعدة (كل جهاز فرعي يحمله) يستطيع حساب السلسلة؛ وحذف آخر الأسطر (الذيل) لا يُكشف بلا
مرساة خارجية.
"""
import hashlib, hmac, json, threading
from datetime import datetime

GENESIS = "GENESIS"
TRIM_KEY = "audit_trim_anchor"
_lock = threading.Lock()


def derive(master_key):
    from cryptography.hazmat.primitives import hashes
    from cryptography.hazmat.primitives.kdf.hkdf import HKDF
    return HKDF(algorithm=hashes.SHA256(), length=32, salt=b"aurex-audit", info=b"audit-chain-v1").derive(bytes(master_key))


def attach(db, master_key):
    """يربط مفتاح السلسلة بكائن القاعدة (كل من يكتب سجل تدقيق عبر هذا الكائن يوقّع تلقائياً)."""
    if master_key:
        try:
            db.audit_key = derive(master_key)
        except Exception:
            pass
    return db


def key_of(db):
    return getattr(db, "audit_key", None)


def mac(key, prev, ts, usr, what):
    msg = "AUD1|%s|%s|%s|%s" % (prev, ts, usr, what)
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).hexdigest()


def _has_cols(db):
    c = db.__dict__.get("_audit_cols")
    if c is None:
        try:
            if db.kind == "mssql":
                c = bool((db.one("SELECT COL_LENGTH('audit','mac') AS n") or {}).get("n"))
            else:
                c = "mac" in {r["name"] for r in db.q("PRAGMA table_info(audit)")}
        except Exception:
            c = False
        if c:
            db.__dict__["_audit_cols"] = True
    return bool(c)


def _last_mac(db):
    if db.kind == "mssql":
        r = db.one("SELECT TOP 1 mac FROM audit WHERE mac<>'' ORDER BY id DESC")
    else:
        r = db.one("SELECT mac FROM audit WHERE mac<>'' ORDER BY id DESC LIMIT 1")
    return r["mac"] if r else GENESIS


def write(db, usr, what, ts=None):
    """يكتب سطر تدقيق (موقّعاً إن وُجد المفتاح والأعمدة). لا يرمي أبداً بسبب السلسلة: الفشل يرجع لسطر عادي."""
    ts = ts or datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    usr, what = str(usr or "")[:60], str(what or "")[:480]
    row = {"ts": ts, "usr": usr, "what": what}
    key = key_of(db)
    if key and _has_cols(db):
        try:
            with _lock:
                prev = _last_mac(db)
                row.update(prev=prev, mac=mac(key, prev, ts, usr, what))
                return db.insert("audit", row)
        except Exception:
            row = {"ts": ts, "usr": usr, "what": what}
    return db.insert("audit", row)


def _trim_allowed(db, key):
    try:
        r = db.one("SELECT v FROM meta WHERE k=?", (TRIM_KEY,))
        d = json.loads(r["v"]) if r and r["v"] else None
        if d and key and hmac.compare_digest(str(d.get("sig", "")), hmac.new(key, ("TRIM|" + json.dumps(d.get("macs", []))).encode(), hashlib.sha256).hexdigest()):
            return set(d.get("macs") or [])
    except Exception:
        pass
    return set()


def record_trim(db, cut_ts):
    """قبل أرشفة (حذف) الأسطر الأقدم من cut_ts: نحفظ بصمات آخر الأسطر الموقّعة المحذوفة (موقّعة بالمفتاح) حتى لا يُعدّ
    أول سطر باقٍ كسراً. يُستدعى من health.trim_audit."""
    key = key_of(db)
    if not key or not _has_cols(db):
        return
    try:
        if db.kind == "mssql":
            rows = db.q("SELECT TOP 50 mac FROM audit WHERE mac<>'' AND ts<? ORDER BY id DESC", (cut_ts,))
        else:
            rows = db.q("SELECT mac FROM audit WHERE mac<>'' AND ts<? ORDER BY id DESC LIMIT 50", (cut_ts,))
        macs = sorted(set([r["mac"] for r in rows]) | _trim_allowed(db, key))[-200:]
        if not macs:
            return
        sig = hmac.new(key, ("TRIM|" + json.dumps(macs)).encode(), hashlib.sha256).hexdigest()
        v = json.dumps({"macs": macs, "sig": sig})
        if db.one("SELECT v FROM meta WHERE k=?", (TRIM_KEY,)):
            db.x("UPDATE meta SET v=? WHERE k=?", (v, TRIM_KEY))
        else:
            db.insert("meta", {"k": TRIM_KEY, "v": v})
    except Exception:
        pass


def verify(db, key=None, limit=5000):
    """يفحص آخر `limit` سطراً (None = الكل). يرجع dict:
    ok (لا كسر)، checked (أسطر موقّعة فُحصت)، legacy (أسطر قديمة قبل السلسلة)، unsigned (غير موقّعة بعد بدء السلسلة)،
    broken: [(id, السبب)] — mac لا يطابق (تعديل/تزوير) أو prev يشير لسطر غير موجود (حذف)."""
    key = key or key_of(db)
    out = {"ok": True, "checked": 0, "legacy": 0, "unsigned": 0, "broken": [], "keyed": bool(key)}
    if not key or not _has_cols(db):
        return out
    if limit:
        lim = int(limit)
        sql = ("SELECT TOP %d id, ts, usr, what, prev, mac FROM audit ORDER BY id DESC" % lim) if db.kind == "mssql" else \
              ("SELECT id, ts, usr, what, prev, mac FROM audit ORDER BY id DESC LIMIT %d" % lim)
        rows = list(reversed(db.q(sql)))
    else:
        rows = db.q("SELECT id, ts, usr, what, prev, mac FROM audit ORDER BY id")
    seen, started, allowed = set(), False, None
    first_id = rows[0]["id"] if rows else 0
    for r in rows:
        m, prev = str(r.get("mac") or ""), str(r.get("prev") or "")
        if not m:
            if started or prev:
                out["unsigned"] += 1
            else:
                out["legacy"] += 1
            continue
        if not started:
            started = True
        out["checked"] += 1
        good = hmac.compare_digest(m, mac(key, prev, str(r["ts"]), str(r["usr"]), str(r["what"])))
        if not good:
            out["broken"].append((r["id"], "تعديل أو تزوير"))
        elif prev != GENESIS and prev not in seen:
            # السابق خارج نافذة الفحص؟ نتأكد من وجوده بالقاعدة قبل الحكم بالحذف
            ok_prev = False
            if limit:
                try:
                    x = db.one("SELECT id FROM audit WHERE mac=?", (prev,))
                    ok_prev = bool(x) and x["id"] < first_id
                except Exception:
                    ok_prev = False
            if not ok_prev:
                if allowed is None:
                    allowed = _trim_allowed(db, key)
                ok_prev = prev in allowed
            if not ok_prev:
                out["broken"].append((r["id"], "سطر محذوف قبله"))
        seen.add(m)
    out["ok"] = not out["broken"]
    return out


# ---------------------------------------------------------------- 100.41.0: سلسلة «سجل التعديلات» (change_log)
# نفس فكرة سجل التدقيق: كل سطر بيحمل بصمة السطر الموقّع قبله + HMAC على كل أعمدته (القيم المشفّرة نفسها)،
# فتعديل سطر أو حذفه من النص أو إضافة سطر من برّا البرنامج بيبيّن بالفحص. السجل إضافة فقط: البرنامج ما فيه أي حذف أو تعديل له.
CHG_FIELDS = ("ts", "usr", "pc", "entity", "ref_id", "emp_id", "field", "old_val", "new_val", "reason", "undo_of", "meta")


def chg_mac(key, prev, row):
    msg = "CHG1|%s|" % prev + "|".join(str(row.get(k, "") if row.get(k) is not None else "") for k in CHG_FIELDS)
    return hmac.new(key, msg.encode("utf-8"), hashlib.sha256).hexdigest()


def _chg_has_cols(db):
    # على الكائن نفسه (مش id(db)): رقم كائن قاعدة مسكّرة ممكن ينعاد لقاعدة تانية لسا ما ترقّت
    c = db.__dict__.get("_chg_cols")
    if c is None:
        try:
            if db.kind == "mssql":
                c = bool((db.one("SELECT COL_LENGTH('change_log','mac') AS n") or {}).get("n"))
            else:
                c = "mac" in {r["name"] for r in db.q("PRAGMA table_info(change_log)")}
        except Exception:
            c = False
        if c:
            db.__dict__["_chg_cols"] = True
    return bool(c)


def _chg_last(db):
    sql = "SELECT TOP 1 mac FROM change_log WHERE mac<>'' ORDER BY id DESC" if db.kind == "mssql" else \
          "SELECT mac FROM change_log WHERE mac<>'' ORDER BY id DESC LIMIT 1"
    r = db.one(sql)
    return r["mac"] if r else GENESIS


def _chg_row(db, row):
    """يحذف الأعمدة الجديدة لو القاعدة لسا ما ترقّت (جهاز فرعي أقدم فتح القاعدة)."""
    if _chg_has_cols(db):
        return row
    return {k: v for k, v in row.items() if k not in ("pc", "reason", "undo_of", "meta", "prev", "mac")}


# مراجعة أمنية 100.41.0: «مرساة» موقّعة لآخر سطر بالسلسلة (رقمه وبصمته) بجدول meta — حذف آخر الأسطر (الذيل) أو
# نزع توقيع آخر سطر كان ما بيبيّن بالفحص لأنه ما في سطر بعده يشير له. الآن الفحص بيتأكد إن سطر المرساة لسا موجود
# وبنفس البصمة، وإن المرساة نفسها موجودة طالما في أسطر موقّعة. (حدّ باقٍ: من يملك القاعدة ويرجّع نسخة قديمة من
# المرساة مع حذف الذيل معها ما بينكشف بلا مرساة خارج القاعدة.)
CHG_ANCHOR = "chg_anchor"


def _anchor_sig(key, rid, m):
    return hmac.new(key, ("ANCHOR1|%d|%s" % (int(rid), m)).encode("utf-8"), hashlib.sha256).hexdigest()


def _anchor_get(db, key):
    """(رقم، بصمة) من المرساة لو توقيعها سليم؛ None لو مش موجودة؛ False لو متلاعب فيها."""
    r = db.one("SELECT v FROM meta WHERE k=?", (CHG_ANCHOR,))
    if not r or not r["v"]:
        return None
    try:
        d = json.loads(r["v"])
        rid, m = int(d["id"]), str(d["mac"])
        return (rid, m) if hmac.compare_digest(str(d.get("sig", "")), _anchor_sig(key, rid, m)) else False
    except (ValueError, TypeError, KeyError):
        return False


def _anchor_set(db, key, rid, m):
    """تتقدّم للأمام بس (جهازين بيكتبوا بنفس اللحظة ما بيرجّعوها لسطر أقدم)."""
    if not rid:
        return
    cur = _anchor_get(db, key)
    if cur and cur[0] >= int(rid):
        return
    v = json.dumps({"id": int(rid), "mac": m, "sig": _anchor_sig(key, rid, m)})
    if cur is None and not db.one("SELECT k FROM meta WHERE k=?", (CHG_ANCHOR,)):
        db.insert("meta", {"k": CHG_ANCHOR, "v": v})
    else:
        db.x("UPDATE meta SET v=? WHERE k=?", (v, CHG_ANCHOR))


def chg_row_ok(db, row):
    """سطر واحد سليم؟ (للتراجع: ما منرجّع شي من سطر متلاعب فيه أو مكتوب من برّا البرنامج.) بلا مفتاح = ما في فحص."""
    key = key_of(db)
    if not key or not _chg_has_cols(db):
        return True
    m = str(row.get("mac") or "")
    return bool(m) and hmac.compare_digest(m, chg_mac(key, str(row.get("prev") or ""), row))


def write_chg(db, row):
    """يكتب سطر تعديل (موقّعاً إن وُجد المفتاح). يرجع رقم السطر."""
    key = key_of(db)
    if key and _chg_has_cols(db):
        try:
            with _lock:
                prev = _chg_last(db)
                m = chg_mac(key, prev, row)
                rid = db.insert("change_log", dict(row, prev=prev, mac=m))
                try:
                    _anchor_set(db, key, rid, m)
                except Exception:
                    pass
                return rid
        except Exception:
            pass
    return db.insert("change_log", _chg_row(db, row))


def write_chg_many(db, rows):
    """دفعة أسطر (اعتماد جماعي/مكافأة لعدة موظفين) بإدخال واحد — السلسلة بتنحسب بالذاكرة."""
    rows = [dict(r) for r in rows]
    if not rows:
        return 0
    key = key_of(db)
    signed = bool(key) and _chg_has_cols(db)
    if not signed:
        rows = [_chg_row(db, r) for r in rows]
    cols = list(CHG_FIELDS) + (["prev", "mac"] if signed else [])
    cols = [c for c in cols if c in rows[0] or c in ("prev", "mac")]
    sql = "INSERT INTO change_log(%s) VALUES(%s)" % (",".join(cols), ",".join("?" * len(cols)))
    with _lock:
        prev = _chg_last(db) if signed else ""
        out = []
        for r in rows:
            if signed:
                r["prev"] = prev; r["mac"] = prev = chg_mac(key, prev, r)
            out.append(tuple(r.get(c, "") for c in cols))
        n = db.many(sql, out)
        if signed:
            try:
                # 100.41.0 (الأداء): آخر سطر بالترتيب (مفتاح أساسي) بدل بحث بعمود mac بلا فهرس — السجل بيكبر للأبد
                # (100 ألف سطر = مسح كامل للجدول مع كل دفعة). لو جهاز تاني كتب بعدنا بنفس اللحظة: البحث القديم.
                x = db.one("SELECT TOP 1 id, mac FROM change_log ORDER BY id DESC" if db.kind == "mssql" else
                           "SELECT id, mac FROM change_log ORDER BY id DESC LIMIT 1")
                if not x or x["mac"] != prev:
                    x = db.one("SELECT id FROM change_log WHERE mac=?", (prev,))
                _anchor_set(db, key, x["id"] if x else 0, prev)
            except Exception:
                pass
        return n


def resign_chg(db):
    """100.41.0: بعد استرجاع نسخة احتياطية (مشفّرة بكلمة سر، ومن مدير النظام بس) الأسطر جاية بلا توقيع لأن التوقيع
    مربوط بمفتاح القاعدة اللي انعملت منها النسخة — بنختمها من جديد بمفتاح هالقاعدة حتى الفحص والتراجع يشتغلوا."""
    key = key_of(db)
    if not key or not _chg_has_cols(db):
        return 0
    rows = db.q("SELECT * FROM change_log ORDER BY id")
    prev, n, last = GENESIS, 0, 0
    with _lock:
        for r in rows:
            r = dict(r); m = chg_mac(key, prev, r)
            if r.get("prev") != prev or r.get("mac") != m:
                db.x("UPDATE change_log SET prev=?, mac=? WHERE id=?", (prev, m, r["id"])); n += 1
            prev, last = m, r["id"]
        db.x("DELETE FROM meta WHERE k=?", (CHG_ANCHOR,))
        if last:
            _anchor_set(db, key, last, prev)
    return n


def verify_chg(db, key=None, limit=20000):
    """يفحص آخر `limit` سطراً من سجل التعديلات: ok، checked، legacy (قبل التوقيع)، unsigned، broken [(id، السبب)]."""
    key = key or key_of(db)
    out = {"ok": True, "checked": 0, "legacy": 0, "unsigned": 0, "broken": [], "keyed": bool(key)}
    if not key or not _chg_has_cols(db):
        return out
    cols = "id, prev, mac, " + ", ".join(CHG_FIELDS)
    if limit:
        lim = int(limit)
        sql = ("SELECT TOP %d %s FROM change_log ORDER BY id DESC" % (lim, cols)) if db.kind == "mssql" else \
              ("SELECT %s FROM change_log ORDER BY id DESC LIMIT %d" % (cols, lim))
        rows = list(reversed(db.q(sql)))
    else:
        rows = db.q("SELECT %s FROM change_log ORDER BY id" % cols)
    seen, started = set(), False
    first_id = rows[0]["id"] if rows else 0
    for r in rows:
        m, prev = str(r.get("mac") or ""), str(r.get("prev") or "")
        if not m:
            out["unsigned" if (started or prev) else "legacy"] += 1
            continue
        started = True; out["checked"] += 1
        if not hmac.compare_digest(m, chg_mac(key, prev, r)):
            out["broken"].append((r["id"], "تعديل أو تزوير"))
        elif prev != GENESIS and prev not in seen:
            ok_prev = False
            if limit:
                try:
                    x = db.one("SELECT id FROM change_log WHERE mac=?", (prev,))
                    ok_prev = bool(x) and x["id"] < first_id
                except Exception:
                    ok_prev = False
            if not ok_prev:
                out["broken"].append((r["id"], "سطر محذوف قبله"))
        seen.add(m)
    _check_tail(db, key, out)
    out["ok"] = not out["broken"]
    return out


def _check_tail(db, key, out):
    """حذف الذيل: سطر المرساة لازم يكون موجود وبنفس البصمة، والمرساة لازم تكون موجودة طالما في أسطر موقّعة."""
    try:
        anc = _anchor_get(db, key)
        if anc is None:
            if db.one("SELECT TOP 1 id FROM change_log WHERE mac<>''" if db.kind == "mssql" else "SELECT id FROM change_log WHERE mac<>'' LIMIT 1"):
                out["broken"].append((0, "مرساة السجل محذوفة — ممكن آخر الأسطر انحذفت"))
            return
        if anc is False:
            out["broken"].append((0, "مرساة السجل متلاعب فيها"))
            return
        x = db.one("SELECT mac FROM change_log WHERE id=?", (anc[0],))
        if not x or not hmac.compare_digest(str(x["mac"] or ""), anc[1]):
            out["broken"].append((anc[0], "آخر الأسطر انحذفت أو انعدّلت"))
    except Exception:
        pass
