"""اعتماد الإضافي (100.38.0).

لما يكون الإعداد «ot_approval» مفعّل، الإضافي اللي بيطلع من البصمات ما بينحسب بالراتب إلا إذا اعتمده المدير:
  - الموظف بيطلب إضافي ليوم (قبله أو بعده) من صفحة الجوال أو تيليجرام، والمدير بيوافق أو بيرفض.
  - المدير كمان بيقدر يعتمد إضافي اشتغله الموظف بدون طلب، من صفحة «اعتماد الإضافي» بسطح المكتب.
  - المحسوب لكل يوم = أقل من (إضافي البصمة) و(مجموع الساعات المعتمدة لهاليوم). الباقي بيبيّن «بانتظار الاعتماد» وما بيندفع.
الإعداد مطفّي افتراضياً، فالزباين الحاليين بيضل الإضافي عندهم بينحسب تلقائياً زي قبل بالضبط.

التخزين بجدول ot_requests. الشهر المقفل ما بينطلب ولا بينعتمد عليه إضافي (نفس قاعدة باقي التعديلات)."""
from datetime import date, datetime, timedelta

STATUS_AR = {"pending": "بانتظار الاعتماد", "approved": "معتمد", "rejected": "مرفوض"}
MAX_HOURS = 16.0                   # أقصى ساعات إضافي بطلب واحد ليوم واحد
BACK_DAYS = 45                     # أقدم يوم بينطلب عليه إضافي
AHEAD_DAYS = 31                    # أبعد يوم قدّام بينطلب عليه إضافي (اعتماد مسبق)
OFF_MSG = "الإضافي عندكم بينحسب تلقائياً من البصمات، وما بيحتاج طلب"


AUDIT_ON, AUDIT_OFF = "تفعيل اعتماد الإضافي قبل احتسابه بالراتب", "إيقاف اعتماد الإضافي قبل احتسابه بالراتب"


def enabled(repo):
    return repo.setting("ot_approval", "0") == "1"


def _next_month(m):
    y, mo = int(m[:4]), int(m[5:7])
    return "%04d-%02d" % (y + mo // 12, mo % 12 + 1)


def _first_open(repo, today=None):
    """أول شهر مفتوح من الشهر الحالي وطالع (نفس قاعدة نسب الضريبة والتأمين)."""
    m = (today or date.today()).strftime("%Y-%m")
    for _ in range(120):
        if not repo.month_closed(m):
            break
        m = _next_month(m)
    return m


def history(repo):
    """100.39.1: سجل تشغيل الميزة [[من_شهر، 1/0], ...] مرتّب. قبل كان تفعيلها بيسري على كل الأشهر حتى المقفلة،
    فإضافي شهر مقفل كان يصير صفر وما في طريقة ترجّعه. هلق التفعيل/الإيقاف بيسري من أول شهر مفتوح بس.
    قواعد فعّلت الميزة بـ 100.38.0 (بلا سجل): السجل بينبني من سجل التدقيق (شهر كل تفعيل وإيقاف)."""
    h = [r for r in repo._json_setting("ot_appr_hist", []) if isinstance(r, list) and len(r) == 2]
    if h:
        return sorted(h, key=lambda r: str(r[0]))
    if not enabled(repo):
        return []
    try:
        ev = repo.db.q("SELECT ts, what FROM audit WHERE what=? OR what=? ORDER BY id", (AUDIT_ON, AUDIT_OFF))
    except Exception:
        ev = []
    out = []
    for r in ev:
        m, on = str(r.get("ts") or "")[:7], 1 if r.get("what") == AUDIT_ON else 0
        if len(m) == 7:
            out = [x for x in out if x[0] < m] + [[m, on]]
    if not out or not out[-1][1]:
        out = [["0000-00", 1]]                     # مفعّلة وما لقينا متى: زي سلوك 100.38.0
    return out


def active_fn(repo):
    """دالة day->bool: هل الإضافي بهاليوم محتاج اعتماد؟ None إذا الميزة عمرها ما اشتغلت (أسرع)."""
    h = history(repo)
    if not any(on for _m, on in h):
        return None

    def on_day(day):
        m, got = str(day)[:7], 0
        for fm, on in h:
            if str(fm) <= m:
                got = on
        return bool(got)
    return on_day


def set_enabled(repo, on, by="", today=None):
    from .repo import SHARED_LOCK
    with SHARED_LOCK:
        h = history(repo)
        m = _first_open(repo, today)
        if h or on:                                # إيقاف ميزة عمرها ما اشتغلت: ما في شي ينسجّل
            h = [r for r in h if str(r[0]) < m] + [[m, 1 if on else 0]]
            repo._set_json_setting("ot_appr_hist", h)
        repo.set_setting("ot_approval", "1" if on else "0")
    repo.audit(by or "system", AUDIT_ON if on else AUDIT_OFF)
    return m


def _day(v):
    if isinstance(v, date):
        return v
    try:
        return datetime.strptime(str(v or "").strip()[:10], "%Y-%m-%d").date()
    except ValueError:
        raise ValueError("تاريخ غير صالح")


def _hours(v):
    try:
        h = round(float(v), 2)
    except (TypeError, ValueError):
        raise ValueError("عدد الساعات غير صالح")
    if not (0.25 <= h <= MAX_HOURS):             # يرفض أيضاً nan و inf (100.39.1: والأقل من ربع ساعة زي ما بتقول الرسالة)
        raise ValueError("عدد الساعات من 0.25 إلى %d" % int(MAX_HOURS))
    return h


def _row(r):
    r = dict(r)
    try:
        r["hours"] = round(float(r.get("hours") or 0), 2)
    except (TypeError, ValueError):
        r["hours"] = 0.0
    return r


def add(repo, emp, day, hours, note="", src="phone", today=None):
    """طلب إضافي من الموظف. يرجع رقم الطلب."""
    if not enabled(repo):
        raise ValueError(OFF_MSG)
    if not emp or not emp.get("active"):
        raise ValueError("الموظف غير موجود أو معطَّل")
    d, h = _day(day), _hours(hours)
    today = today or date.today()
    if d < today - timedelta(days=BACK_DAYS) or d > today + timedelta(days=AHEAD_DAYS):
        raise ValueError("اليوم لازم يكون خلال آخر %d يوم أو الشهر الجاي" % BACK_DAYS)
    repo.guard_open_month(d.isoformat()[:7], "طلب إضافي")
    if repo.db.one("SELECT id FROM ot_requests WHERE emp_id=? AND day=? AND status='pending'", (emp["id"], d.isoformat())):
        raise ValueError("عندك طلب إضافي لهاليوم بانتظار الرد")
    rid = repo.db.insert("ot_requests", {"emp_id": emp["id"], "day": d.isoformat(), "hours": h, "note": str(note or "")[:200].strip(),
                                         "status": "pending", "src": str(src)[:12], "created": datetime.now().strftime("%Y-%m-%d %H:%M"),
                                         "decided_by": "", "decided": ""})
    repo.audit(emp.get("name", ""), "طلب إضافي %s ساعة ليوم %s" % (h, d.isoformat()))
    return rid


def requests(repo, status=None, emp_id=None, month=None, d_from=None, d_to=None):
    sql, p = "SELECT * FROM ot_requests WHERE 1=1", []
    if status:
        sql += " AND status=?"; p.append(status)
    if emp_id:
        sql += " AND emp_id=?"; p.append(emp_id)
    if month:
        sql += " AND day LIKE ?"; p.append(str(month)[:7] + "%")
    if d_from:
        sql += " AND day>=?"; p.append(str(d_from)[:10])
    if d_to:
        sql += " AND day<=?"; p.append(str(d_to)[:10])
    return [_row(r) for r in repo.db.q(sql + " ORDER BY id DESC", tuple(p))]


def get(repo, rid):
    r = repo.db.one("SELECT * FROM ot_requests WHERE id=?", (int(rid),))
    return _row(r) if r else None


def decide(repo, rid, approve, by="", hours=None):
    """قرار المدير على طلب معلّق. hours (اختياري) = اعتماد عدد ساعات غير المطلوب. يرجع الطلب، أو None إن بُتّ فيه."""
    r = get(repo, rid)
    if not r or r["status"] != "pending":
        return None
    repo.guard_open_month(r["day"][:7], "اعتماد إضافي")
    h = r["hours"]
    if approve and hours is not None:
        h = _hours(hours)
    n = repo.db.x("UPDATE ot_requests SET status=?, hours=?, decided_by=?, decided=? WHERE id=? AND status='pending'",
                  ("approved" if approve else "rejected", h, str(by or "")[:60], datetime.now().strftime("%Y-%m-%d %H:%M"), r["id"]))
    if n == 0:                                     # 100.39.1: مدير تاني سبقه (جوال/تيليجرام/الكمبيوتر بنفس اللحظة)
        return None
    old_h = r["hours"]
    r.update(status="approved" if approve else "rejected", hours=h)
    repo.audit(by or "system", "%s طلب إضافي #%d (%s ساعة ليوم %s)" % ("اعتماد" if approve else "رفض", r["id"], h, r["day"]))
    _log(repo, by, r["id"], r["emp_id"], "طلب إضافي ليوم %s" % r["day"], "معلّق · %g ساعة" % old_h, "%s · %g ساعة" % ("معتمد" if approve else "مرفوض", h))
    return r


def _log(repo, by, rid, emp_id, field, old, new):
    """100.41.0: كل قرار إضافي بسجل التعديلات (قبل/بعد)."""
    try:
        repo.log_change(by, "ot", rid, emp_id, field, old, new)
    except Exception:
        pass


def approve_worked(repo, emp_id, day, hours, by="", approve=True):
    """المدير بيعتمد (أو بيرفض) إضافي اشتغله الموظف بدون ما يطلب. بيسجّل قرار جاهز لليوم."""
    d, h = _day(day), _hours(hours)
    repo.guard_open_month(d.isoformat()[:7], "اعتماد إضافي")
    rid = repo.db.insert("ot_requests", {"emp_id": int(emp_id), "day": d.isoformat(), "hours": h, "note": "اعتماد من المدير",
                                         "status": "approved" if approve else "rejected", "src": "manager",
                                         "created": datetime.now().strftime("%Y-%m-%d %H:%M"), "decided_by": str(by or "")[:60],
                                         "decided": datetime.now().strftime("%Y-%m-%d %H:%M")})
    repo.audit(by or "system", "%s إضافي %s ساعة للموظف #%d ليوم %s" % ("اعتماد" if approve else "رفض", h, int(emp_id), d.isoformat()))
    _log(repo, by, rid, emp_id, "إضافي ليوم %s" % d.isoformat(), "", "%s · %g ساعة" % ("معتمد" if approve else "مرفوض", h))
    return rid


def set_day_hours(repo, emp_id, day, hours, by=""):
    """100.39.1: «اعتماد بعدد ساعات» ليوم إله اعتماد من قبل = الرقم الجديد هو المعتمد لليوم (مش زيادة عليه).
    قبل كان بيضيف قرار جديد فوق القديم: معتمد ساعة + 2 = 3، وما كان في طريقة لتقليل يوم معتمد."""
    d, h = _day(day), _hours(hours)
    repo.guard_open_month(d.isoformat()[:7], "اعتماد إضافي")
    rows = repo.db.q("SELECT id, hours FROM ot_requests WHERE emp_id=? AND day=? AND status='approved' ORDER BY id", (int(emp_id), d.isoformat()))
    if not rows:
        return approve_worked(repo, emp_id, d, h, by)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    with repo.db.tx():                            # raw_x: نفس اتصال المعاملة (على SQL Server db.x بياخذ اتصال تاني من المجمع)
        for r in rows[:-1]:                       # قرارات قديمة لنفس اليوم: بتنطوى تحت الرقم الجديد
            repo.raw_x("UPDATE ot_requests SET hours=0, decided_by=?, decided=? WHERE id=?", (str(by or "")[:60], now, r["id"]))
        repo.raw_x("UPDATE ot_requests SET hours=?, decided_by=?, decided=? WHERE id=?", (h, str(by or "")[:60], now, rows[-1]["id"]))
    old = round(sum(float(r.get("hours") or 0) for r in rows), 2)
    repo.audit(by or "system", "تعديل الإضافي المعتمد للموظف #%d ليوم %s من %s إلى %s ساعة" % (int(emp_id), d.isoformat(), old, h))
    _log(repo, by, rows[-1]["id"], emp_id, "الإضافي المعتمد ليوم %s" % d.isoformat(), "%g ساعة" % old, "%g ساعة" % h)
    return rows[-1]["id"]


def bulk(repo, items, approve, by=""):
    """100.39.1: اعتماد/رفض مجموعة أيام من صفحة الاعتماد دفعة وحدة (بالخلفية). قبل كان كل يوم 4 رحلات للقاعدة على
    خيط الواجهة: 800 يوم = ~3300 رحلة (~7 ثواني تعليق على السيرفر). items: صفوف board() بحالة pending أو none.
    يرجع (عدد المنفّذ، [أخطاء])."""
    closed = set(repo.closed_months())
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    st, who = ("approved" if approve else "rejected"), str(by or "")[:60]
    done, errs, log, chg = 0, [], [], []
    upd, ins = [], []
    for r in items:
        if r["day"][:7] in closed:
            errs.append("%s %s: %s" % (r["name"], r["day"], "الشهر مقفل")); continue
        if r["status"] == "pending" and r.get("rid"):
            upd.append(r)
        elif r["status"] == "none":
            try:
                h = _hours(r["worked"])
            except ValueError as ex:
                errs.append("%s %s: %s" % (r["name"], r["day"], ex)); continue
            ins.append((r, h))
    # 100.41.0 (الأداء): دفعة وحدة بدل رحلة للقاعدة لكل يوم (300 يوم = 300 رحلة): قراءة واحدة للطلبات اللي لسا معلّقة
    # (لكل 500)، ثم تحديث وإدخال بـ executemany داخل نفس المعاملة — نفس النتيجة: اللي انحسم من جهاز تاني ما بيتغيّر.
    with repo.db.tx():
        from .repo import _chunks, _sig_tables
        still = set()
        for part in _chunks(sorted({int(r["rid"]) for r in upd})):
            cur = repo.db.raw.cursor()
            cur.execute("SELECT id FROM ot_requests WHERE status='pending' AND id IN (%s)" % ",".join("?" * len(part)), tuple(part))
            still |= {int(x[0]) for x in cur.fetchall()}
        seen = set()                              # نفس الطلب مرتين بالقائمة = مرة وحدة (متل قبل)
        upd = [r for r in upd if int(r["rid"]) in still and not (int(r["rid"]) in seen or seen.add(int(r["rid"])))]
        if upd:
            repo.raw_many("UPDATE ot_requests SET status=?, decided_by=?, decided=? WHERE id=? AND status='pending'", [(st, who, now, int(r["rid"])) for r in upd])
        if ins:
            repo.raw_many("INSERT INTO ot_requests(emp_id, day, hours, note, status, src, created, decided_by, decided) VALUES(?,?,?,?,?,?,?,?,?)",
                          [(int(r["emp_id"]), r["day"], h, "اعتماد من المدير", st, "manager", now, who, now) for r, h in ins])
    _sig_tables("ot_requests")
    for r in upd:
        done += 1; log.append("#%d" % r["rid"])
        chg.append(("ot", r["rid"], r["emp_id"], "طلب إضافي ليوم %s" % r["day"], "معلّق · %g ساعة" % float(r.get("asked") or r.get("worked") or 0),
                    "%s · %g ساعة" % ("معتمد" if approve else "مرفوض", float(r.get("asked") or r.get("worked") or 0))))
    for r, h in ins:
        done += 1; log.append("%s %s %s" % (r.get("code") or r["emp_id"], r["day"], h))
        chg.append(("ot", 0, r["emp_id"], "إضافي ليوم %s" % r["day"], "", "%s · %g ساعة" % ("معتمد" if approve else "مرفوض", h)))
    if chg:
        try:
            repo.log_changes(chg, by)
        except Exception:
            pass
    if done:
        repo.audit(by or "system", "%s إضافي لـ %d يوم: %s%s" % ("اعتماد" if approve else "رفض", done, "، ".join(log[:25]), "…" if len(log) > 25 else ""))
    return done, errs


def approved_map(repo, d_from, d_to, emp_id=None):
    """{emp_id: {day: ساعات معتمدة}} لمدى أيام — قراءة وحدة للمدى كله."""
    out = {}
    for r in requests(repo, "approved", emp_id, d_from=d_from, d_to=d_to):
        dd = out.setdefault(r["emp_id"], {})
        dd[r["day"]] = round(dd.get(r["day"], 0) + r["hours"], 2)
    return out


def decided_days(repo, month, emp_id=None):
    """{(emp_id, day): آخر حالة} لكل الأيام اللي إلها طلب أو قرار بالشهر."""
    out = {}
    for r in sorted(requests(repo, None, emp_id, month), key=lambda x: x["id"]):
        out[(r["emp_id"], r["day"])] = r["status"]
    return out


def apply(rows, s, amap, active=None):
    """يقص إضافي كل يوم على المعتمد له. بيعدّل rows و s بمكانهم:
    row["ot"] = المعتمد، row["ot_raw"] = إضافي البصمة، row["ot_wait"] = غير المعتمد.
    s["ot"] = مجموع المعتمد، s["ot_raw"]، s["ot_wait"] (ساعات ما بتندفع — حتى بالراتب بالساعة).
    active (100.39.1): دالة day->bool؛ الأيام قبل تفعيل الميزة بيضل إضافيها تلقائي زي ما كان."""
    amap = amap or {}
    if active is not None and not any(active(r["date"]) for r in rows if float(r.get("ot") or 0) > 0):
        return rows, s
    raw = wait = 0.0
    for r in rows:
        o = float(r.get("ot") or 0)
        if o <= 0:
            continue
        raw += o
        if active is not None and not active(r["date"]):
            continue
        ok = round(min(o, float(amap.get(r["date"], 0) or 0)), 2)
        r["ot_raw"], r["ot"], r["ot_wait"] = o, ok, round(o - ok, 2)
        wait += o - ok
    s["ot_raw"] = round(raw, 2) if raw else round(float(s.get("ot") or 0), 2)
    s["ot_wait"] = round(wait, 2)
    s["ot"] = round(max(0.0, float(s.get("ot") or 0) - wait), 2)
    return rows, s


def board(repo, month, data=None):
    """قائمة صفحة الاعتماد: كل يوم فيه إضافي بالبصمة أو طلب، مع حالته.
    data: نتيجة attendance.month_all لنفس الشهر (اختياري، وإلا بتنحسب). يرجع قائمة مرتبة: المعلّق أول."""
    from . import attendance as A
    data = data if data is not None else A.month_all(repo, month)
    names = {x["emp"]["id"]: x["emp"] for x in data}
    act = active_fn(repo)
    if act is not None and not act(str(month)[:7] + "-01"):
        return []                                  # 100.39.1: شهر قبل تفعيل الاعتماد — إضافيه تلقائي، ما في شي يستنى
    reqs = requests(repo, None, None, month)
    by_day = {}
    for r in sorted(reqs, key=lambda x: x["id"]):
        if r["emp_id"] in names:
            by_day.setdefault((r["emp_id"], r["day"]), []).append(r)
    out, seen = [], set()
    for x in data:
        e = x["emp"]
        for row in x["rows"]:
            o = float(row.get("ot_raw", row.get("ot")) or 0)
            if o <= 0:
                continue
            key = (e["id"], row["date"]); seen.add(key)
            rs = by_day.get(key, [])
            pend = [r for r in rs if r["status"] == "pending"]
            appr = round(sum(r["hours"] for r in rs if r["status"] == "approved"), 2)
            rej = any(r["status"] == "rejected" for r in rs)
            st = "pending" if pend else ("approved" if appr > 0 else ("rejected" if rej else "none"))
            out.append({"emp_id": e["id"], "name": e["name"], "code": e.get("code", ""), "day": row["date"], "worked": round(o, 2),
                        "asked": round(sum(r["hours"] for r in pend), 2) or None, "approved": appr, "status": st,
                        "rid": pend[-1]["id"] if pend else None, "note": (pend[-1]["note"] if pend else (rs[-1]["note"] if rs else ""))})
    for key, rs in by_day.items():               # طلبات ليوم ما فيه إضافي بالبصمة (لسا ما اشتغله، أو اعتماد مسبق)
        if key in seen:
            continue
        e = names[key[0]]
        pend = [r for r in rs if r["status"] == "pending"]
        appr = round(sum(r["hours"] for r in rs if r["status"] == "approved"), 2)
        st = "pending" if pend else ("approved" if appr > 0 else "rejected")
        out.append({"emp_id": e["id"], "name": e["name"], "code": e.get("code", ""), "day": key[1], "worked": 0.0,
                    "asked": round(sum(r["hours"] for r in pend), 2) or None, "approved": appr, "status": st,
                    "rid": pend[-1]["id"] if pend else None, "note": rs[-1]["note"]})
    order = {"pending": 0, "none": 1, "approved": 2, "rejected": 3}
    out.sort(key=lambda r: (order[r["status"]], r["day"], r["name"]))
    return out


def pending_count(repo):
    try:
        return int((repo.db.one("SELECT COUNT(*) AS n FROM ot_requests WHERE status='pending'") or {}).get("n") or 0)
    except Exception:
        return 0
