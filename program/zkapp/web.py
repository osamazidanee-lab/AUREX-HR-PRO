import hmac, io, os, re, secrets, sqlite3, threading, time, traceback, zipfile
from datetime import date, datetime, timedelta
from functools import wraps
from flask import Flask, Response, abort, flash, g, jsonify, redirect, render_template, request, send_file, session
from jinja2 import DictLoader
from markupsafe import Markup, escape
from . import licformat as lf, backup, brand, db, devices, exports, icons, license as lic, payroll, security as sec, ui, vault
from .config import BACKUP_DIR, DATA_DIR, TS_FMT, VERSION

app = Flask(__name__)
app.jinja_env.loader = DictLoader(ui.T)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict", SESSION_COOKIE_NAME="zk_session",
                  MAX_CONTENT_LENGTH=200 * 1024 * 1024)
_dummy = {}
_started = {"bg": False}
MICON = {"finger": "fingerprint", "palm": "hand", "password": "key", "card": "card", "face": "smile", "manual": "edit", "other": "fingerprint"}


def _t(url, label, icon, perm=None, desc="", own=True):
    return dict(url=url, label=label, icon=icon, perm=perm, desc=desc, own=own)


# مسار → ميزة في الترخيص (أطول بادئة تفوز)
FEAT_PATHS = [("/departments", "hr"), ("/leaves", "hr"), ("/advances", "hr"), ("/payroll", "payroll"), ("/payslip", "payroll"),
              ("/shifts", "shifts"), ("/holidays", "shifts"), ("/devices", "devices"), ("/live", "devices"), ("/api/live", "devices"),
              ("/biometrics", "biometrics"), ("/report", "reports"), ("/backup", "backup"), ("/users", "users"), ("/audit", "audit")]


def feat_for(path):
    if "/export" in path:
        return "export"
    for pre, f in sorted(FEAT_PATHS, key=lambda x: -len(x[0])):
        if path == pre or path.startswith(pre + "/"):
            return f
    return None


GROUPS = [
    dict(key="hr", title="الموارد البشرية", icon="briefcase", hue=268, special=True,
         desc="ملفات الموظفين بالعربي والإنجليزي، الأقسام، الإجازات، السلف، الورديات والرواتب في مكان واحد",
         tiles=[_t("/employees", "الموظفون", "users", None, "ملفات كاملة + أرقام المستخدمين"),
                _t("/departments", "الأقسام", "building", "hr", "هيكلة الشركة"),
                _t("/leaves", "الإجازات", "sun", "hr", "سنوية · مرضية · بدون راتب"),
                _t("/advances", "السلف", "wallet", "hr", "أقساط تُخصم تلقائياً"),
                _t("/shifts", "الورديات", "layers", "shifts", "تفعيل/تعطيل + ليلية"),
                _t("/holidays", "العطل الرسمية", "calendar", "shifts", "أيام العطل"),
                _t("/payroll", "الرواتب", "dollar", "payroll", "كشف · قسائم · اعتماد", False)]),
    dict(key="att", title="الحضور والبصمة", icon="fingerprint", hue=205, desc="الالتقاط المباشر من الأجهزة وسجل البصمات وطرق التسجيل",
         tiles=[_t("/live", "البصمات المباشرة", "activity", None, "لحظة بلحظة"),
                _t("/punches", "سجل البصمات", "list", "punches", "بحث وإضافة يدوية"),
                _t("/devices", "أجهزة البصمة", "device", "devices", "اتصال · جمع · سحب مستخدمين"),
                _t("/biometrics", "طرق التسجيل", "fingerprint", "devices", "إصبع · كف · كلمة مرور"),
                _t("/holidays", "العطل", "calendar", "shifts", "", False)]),
    dict(key="pay", title="الرواتب والمالية", icon="dollar", hue=152, desc="رواتب بالساعة أو شهرية، بدلات، سلف، تأمين وضريبة، واعتماد الشهر",
         tiles=[_t("/payroll", "كشف الرواتب", "dollar", "payroll", "حساب واعتماد وصرف"),
                _t("/advances", "السلف", "wallet", "hr", "", False),
                _t("/settings#pay", "قواعد الرواتب", "percent", "settings", "تأمين · ضريبة · خصومات", False)]),
    dict(key="rep", title="التقارير", icon="chart", hue=38, desc="تقارير الدوام الشهرية وتصديرها Excel / PDF",
         tiles=[_t("/report", "تقرير الدوام", "chart", "reports", "لكل موظف + تصدير"),
                _t("/payroll", "تقرير الرواتب", "dollar", "payroll", "", False)]),
    dict(key="adm", title="الإدارة والحماية", icon="shield", hue=345, desc="المستخدمون والصلاحيات، مركز الحماية، النسخ الاحتياطي، التدقيق والإعدادات",
         tiles=[_t("/users", "المستخدمون", "user", "users", "حسابات وصلاحيات"),
                _t("/security", "مركز الحماية", "lock", "settings", "حالة التشفير والتدقيق"),
                _t("/backup", "النسخ الاحتياطي", "database", "backup", "مشفّر + يومي تلقائي"),
                _t("/audit", "سجل التدقيق", "eye", "audit", "كل إجراء مسجّل"),
                _t("/settings", "الإعدادات", "sliders", "settings", "عام · دوام · رواتب"),
                _t("/license", "الترخيص", "key", "settings", "كود التفعيل")]),
]
STATUS_CLS = {"حاضر": "ok", "متأخر": "warn", "غياب": "bad", "بصمة ناقصة": "warn", "عمل في عطلة": "ok", "إجازة": "ok", "إجازة بدون راتب": "warn"}


def ic(name, cls=""):
    return Markup('<svg class="ic %s"><use href="#i-%s"/></svg>') % (cls, name)


def tile(url, label, icon, hue, desc=""):
    return Markup('<a class="tile" href="{}" style="--h:{}"><span class="ico">{}</span><b>{}</b><small>{}</small></a>').format(url, hue, ic(icon), label, desc)


def auth_chips(s):
    out = []
    for k in str(s or "").split(","):
        if k in payroll.METHODS:
            out.append(Markup('<i title="{}">{}</i>').format(payroll.METHODS[k], ic(MICON[k])))
    return Markup('<span class="auth">') + Markup("").join(out) + Markup("</span>") if out else Markup('<span class="mut">—</span>')


def setup():
    app.secret_key = sec.new_session_secret()
    _dummy["h"] = sec.hash_pw("dummy-password-1")


def on_unlocked(background=True):
    """يُستدعى بعد فتح القاعدة: يشغّل الالتقاط المباشر والنسخ التلقائي مرة واحدة."""
    if background and not _started["bg"]:
        _started["bg"] = True
        devices.start_background()
        backup.start_background()


def attach(key, background=True):
    db.open_db(key)
    on_unlocked(background)


# ------------------------------------------------------------------ مساعدات
def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


def num(v, default=0.0, lo=0.0, hi=1e9):
    try:
        return min(hi, max(lo, float(str(v).replace(",", "."))))
    except (TypeError, ValueError):
        return default


def month_arg():
    m = request.args.get("month", "")
    return m if re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", m) else date.today().strftime("%Y-%m")


def need(*perms):
    def deco(fn):
        @wraps(fn)
        def w(*a, **k):
            if not any(p in g.perms for p in perms):
                sec.audit(g.user["username"], "denied", "%s %s" % (request.method, request.path))
                return render_template("error.html", code=403, msg="ليست لديك صلاحية لهذه الصفحة"), 403
            return fn(*a, **k)
        return w
    return deco


def weekend_text(s):
    return "، ".join(payroll.DAYS_AR[int(i)] for i in str(s).split(",") if i.strip().isdigit()) or "-"


def _perm_ok(it):
    f = "payroll" if it["url"].endswith("#pay") else feat_for(it["url"].split("#")[0])
    if f and not lic.has(f):
        return False
    return not it["perm"] or it["perm"] in getattr(g, "perms", set())


def current_group():
    p = request.path
    if p.startswith("/g/"):
        return next((x for x in GROUPS if x["key"] == p[3:]), None)
    best, bl = None, 0
    for x in GROUPS:
        for it in x["tiles"]:
            u = it["url"].split("#")[0]
            if it["own"] and (p == u or p.startswith(u + "/")) and len(u) > bl:
                best, bl = x, len(u)
    return best


app.jinja_env.globals.update(tile_ok=_perm_ok, csrf_token=csrf_token, weekend_text=weekend_text, cls=lambda s: STATUS_CLS.get(s, "off"), ic=ic, tile=tile,
                             auth_chips=auth_chips, sprite=Markup(icons.sprite()), methods=payroll.METHODS, micon=MICON,
                             stypes=payroll.SALARY_TYPES, kinds=payroll.LEAVE_KINDS,
                             csrf=lambda: Markup('<input type="hidden" name="_csrf" value="%s">' % csrf_token()))


def _licwarn():
    i = lic.info()
    if i and i["exp"]:
        d = (i["exp"] - date.today()).days
        if d <= 30:
            return "ينتهي الترخيص خلال %d يوم (%s) - تواصل مع المالك للتجديد" % (max(d, 0), i["exp"].isoformat())
    return ""


def emp_room():
    """عدد الموظفين الجدد المسموح إضافتهم حسب الترخيص (None = بلا حد)."""
    mx = lic.limits()[0]
    if not mx:
        return None
    return max(0, mx - db.one("SELECT COUNT(*) c FROM employees")["c"])


@app.context_processor
def ctx():
    opened = db.is_open()
    gs = []
    if getattr(g, "user", None):
        for x in GROUPS:
            gs.append(dict(x, visible=any(_perm_ok(it) for it in x["tiles"])))
    return {"user": getattr(g, "user", None), "can": lambda p: p in getattr(g, "perms", set()), "groups": gs,
            "grp": current_group() if getattr(g, "user", None) else None,
            "company": db.get("company", "") if opened else "", "version": VERSION,
            "theme": (db.get("theme", "dark") if opened else "dark"),
            "licinfo": lic.info() if opened else None, "licwarn": _licwarn() if opened else ""}


# ------------------------------------------------------------------ بوابة الحماية
@app.before_request
def gate():
    host = (request.host or "").rsplit(":", 1)[0].lower().strip("[]")
    if host not in ("127.0.0.1", "localhost", "::1") or request.remote_addr not in ("127.0.0.1", "::1", None):
        abort(400)
    if request.path.startswith("/static/"):
        return
    if request.method == "POST":
        tok = request.form.get("_csrf") or request.headers.get("X-CSRF") or ""
        if not tok or not hmac.compare_digest(tok, session.get("_csrf", "")):
            abort(400)
    if request.path == "/request":
        return None
    if not db.is_open():
        return None if request.path == "/unlock" else redirect("/unlock")
    if request.path == "/unlock":
        return redirect("/")
    ok, reason, _ = lic.status()
    if not ok:
        if request.path != "/activate":
            return redirect("/activate")
        return
    if request.path == "/activate":
        return redirect("/")
    if not db.one("SELECT 1 FROM users LIMIT 1"):
        return None if request.path == "/setup" else redirect("/setup")
    if request.path in ("/login",):
        return
    uid = session.get("uid")
    row = db.one("SELECT * FROM users WHERE id=? AND active=1", (uid,)) if uid else None
    idle = int(db.get("idle_minutes", "60") or 60) * 60
    if not row or time.time() - session.get("last", 0) > idle:
        session.pop("uid", None)
        if request.path.startswith("/api/") or request.method == "POST" and request.headers.get("X-CSRF"):
            return jsonify(error="انتهت الجلسة"), 401
        return redirect("/login")
    session["last"] = time.time()
    g.user, g.perms = row, sec.user_perms(row)
    f = feat_for(request.path)
    if f and not lic.has(f):
        return render_template("error.html", code=403, msg="هذه الميزة غير مشمولة في ترخيصك الحالي. تواصل مع المالك لترقية الترخيص."), 403


@app.after_request
def headers(r):
    r.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; "
                                            "script-src 'self'; frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'")
    r.headers["X-App"] = "ZKAttendancePro"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    r.headers["Cross-Origin-Resource-Policy"] = "same-origin"
    r.headers["Cross-Origin-Opener-Policy"] = "same-origin"
    r.headers["Permissions-Policy"] = "camera=(), microphone=(), geolocation=(), payment=()"
    if not request.path.startswith("/static/"):
        r.headers["Cache-Control"] = "no-store"
    return r


@app.errorhandler(400)
def e400(e):
    return render_template("error.html", code=400, msg="طلب غير صالح (انتهت صلاحية الصفحة، أعد تحميلها)"), 400


@app.errorhandler(404)
def e404(e):
    return render_template("error.html", code=404, msg="الصفحة غير موجودة"), 404


@app.errorhandler(Exception)
def e500(e):
    if isinstance(e, db.Locked):
        return redirect("/unlock")
    try:
        with open(os.path.join(DATA_DIR, "crash.log"), "a", encoding="utf-8") as f:
            f.write("[%s] %s\n%s\n" % (datetime.now().strftime(TS_FMT), request.path, traceback.format_exc()))
    except Exception:
        pass
    return render_template("error.html", code=500, msg="حدث خطأ غير متوقع وتم تسجيله في crash.log"), 500


@app.route("/static/app.css")
def css():
    return Response(ui.CSS, mimetype="text/css")


@app.route("/static/app.js")
def js():
    return Response(ui.JS, mimetype="application/javascript")


@app.route("/static/logo.jpg")
def logo_jpg():
    return Response(brand.LOGO_JPG, mimetype="image/jpeg", headers={"Cache-Control": "public, max-age=86400"})


@app.route("/static/mark.png")
def mark_png():
    return Response(brand.MARK_PNG, mimetype="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.route("/static/favicon.ico")
def favicon():
    return Response(brand.FAVICON, mimetype="image/png", headers={"Cache-Control": "public, max-age=86400"})


@app.route("/static/theme.js")
def theme_js():
    return Response(ui.THEME_JS, mimetype="application/javascript")


# ------------------------------------------------------------------ قفل قاعدة البيانات / تفعيل / دخول
@app.route("/unlock", methods=["GET", "POST"])
def unlock():
    reason = ""
    if request.method == "POST":
        wait = sec.locked(("unlock", ""))
        if wait > 0:
            reason = "محاولات كثيرة. انتظر %d ثانية." % wait
        else:
            code = request.form.get("dbcode", "")
            ok, reason, key = lic.verify_dbcode(code)
            if ok:
                try:
                    db.open_db(key)
                except db.BadKey:
                    ok, reason = False, "هذا الكود لا يفتح قاعدة البيانات الموجودة على هذا الجهاز"
            if ok:
                if request.form.get("remember"):
                    vault.remember(lic._b32d(lf.extract_code(code, lf.TAG_DB)))
                on_unlocked()
                sec.audit("-", "db_unlock", "")
                return redirect("/")
            sec.fail(("unlock", ""))
    return render_template("unlock.html", mid=lic.machine_id(), exists=db.exists(), reason=reason, dpapi=vault.supported())


@app.route("/request")
def request_page():
    """طلب التفعيل بالبريد: يجهّز رسالة جاهزة لبريد المالك (لا تُخزَّن كلمات سر بريد داخل البرنامج)."""
    a = request.args
    name, phone, email = a.get("name", "").strip()[:60], a.get("phone", "").strip()[:30], a.get("email", "").strip()[:80]
    mid = lic.machine_id()
    body = lf.build_request(name, phone, email, mid) if name else ""
    to = lic.owner_email()
    link = lf.mailto(to, "طلب تفعيل ZK Attendance Pro - " + (name or mid), body) if (body and to) else ""
    bot = lic.telegram_bot()
    tg = "https://t.me/%s?start=%s" % (bot, mid.replace("-", "")) if bot else ""
    return render_template("request.html", mid=mid, name=name, phone=phone, email=email, body=body, link=link, to=to, tg=tg, title="طلب التفعيل")


@app.route("/activate", methods=["GET", "POST"])
def activate():
    reason = ""
    if request.method == "POST":
        ok, reason = lic.activate(request.form.get("key", ""))
        if ok:
            return redirect("/")
    return render_template("activate.html", mid=lic.machine_id(), reason=reason)


@app.route("/license", methods=["GET", "POST"])
@need("settings")
def license_page():
    if request.method == "POST":
        ok, msg = lic.activate(request.form.get("key", ""))
        flash("تم حفظ الكود" if ok else msg, "ok" if ok else "error")
        sec.audit(g.user["username"], "license", "ok" if ok else msg)
        return redirect("/license")
    st = lic.status(True)
    return render_template("license.html", st=st, li=lic.info(), feats=lf.FEATURES, mid=lic.machine_id(), title="الترخيص",
                           n_emp=db.one("SELECT COUNT(*) c FROM employees")["c"], n_dev=db.one("SELECT COUNT(*) c FROM devices")["c"])


@app.route("/setup", methods=["GET", "POST"])
def setup_page():
    if db.one("SELECT 1 FROM users LIMIT 1"):
        return redirect("/login")
    if request.method == "POST":
        u, p, p2 = request.form.get("u", "").strip(), request.form.get("p", ""), request.form.get("p2", "")
        err = "" if re.fullmatch(r"[\w.\-]{3,32}", u) else "اسم المستخدم 3-32 حرفاً (أحرف/أرقام/نقطة/شرطة)"
        err = err or ("كلمتا السر غير متطابقتين" if p != p2 else sec.strong_enough(p, u))
        if err:
            flash(err, "error")
        else:
            db.x("INSERT INTO users(username,full_name,pass_hash,role,created) VALUES(?,?,?,?,?)",
                 (u, request.form.get("fn", "").strip()[:60], sec.hash_pw(p), "admin", datetime.now().strftime(TS_FMT)))
            sec.audit(u, "setup", "تم إنشاء حساب المدير")
            return redirect("/login")
    return render_template("setup.html")


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        u, p = request.form.get("u", "").strip(), request.form.get("p", "")
        wait = sec.locked(("u", u.lower()))
        if wait > 0:
            flash("محاولات كثيرة فاشلة. انتظر %d ثانية." % wait, "error")
            return render_template("login.html")
        row = db.one("SELECT * FROM users WHERE username=? COLLATE NOCASE AND active=1", (u,))
        ok = sec.check_pw(p, row["pass_hash"] if row else _dummy.get("h", "x")) and row
        if ok:
            sec.ok_login(("u", u.lower()))
            session.clear()
            session["uid"], session["last"] = row["id"], time.time()
            db.x("UPDATE users SET last_login=? WHERE id=?", (datetime.now().strftime(TS_FMT), row["id"]))
            sec.audit(row["username"], "login", "")
            return redirect("/")
        sec.fail(("u", u.lower()))
        sec.audit(u or "-", "login_failed", "")
        time.sleep(0.5)
        flash("بيانات الدخول غير صحيحة", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    if getattr(g, "user", None):
        sec.audit(g.user["username"], "logout", "")
    session.clear()
    return redirect("/login")


@app.post("/password")
def change_pw():
    old, new = request.form.get("old", ""), request.form.get("new", "")
    err = "" if sec.check_pw(old, g.user["pass_hash"]) else "كلمة السر الحالية خاطئة"
    err = err or sec.strong_enough(new, g.user["username"])
    if err:
        flash(err, "error")
    else:
        db.x("UPDATE users SET pass_hash=? WHERE id=?", (sec.hash_pw(new), g.user["id"]))
        sec.audit(g.user["username"], "password_change", "")
        flash("تم تغيير كلمة السر", "ok")
    return redirect("/settings")


# ------------------------------------------------------------------ الرئيسية
@app.route("/")
def home():
    return render_template("home.html", s=payroll.today_status(), title="الرئيسية")


@app.route("/g/<key>")
def group_page(key):
    grp = next((x for x in GROUPS if x["key"] == key), None)
    if not grp:
        abort(404)
    extra = None
    if key == "hr":
        n = lambda sql: db.one(sql)[0]
        extra = [("موظف فعّال", n("SELECT COUNT(*) FROM employees WHERE active=1"), "users"), ("قسم", n("SELECT COUNT(*) FROM departments"), "building"),
                 ("وردية مفعّلة", n("SELECT COUNT(*) FROM shifts WHERE active=1"), "layers"),
                 ("إجازة بانتظار الاعتماد", n("SELECT COUNT(*) FROM leaves WHERE status='pending'"), "sun")]
    return render_template("group.html", extra=extra, title=grp["title"])


@app.route("/live")
def live_page():
    return render_template("live.html", title="البصمات المباشرة")


@app.route("/api/live")
def api_live():
    since = int(num(request.args.get("since", 0), 0, 0, 2 ** 62))
    mx = db.one("SELECT COALESCE(MAX(id),0) m FROM punches")["m"]
    sql = ("SELECT p.id,p.ts,p.code,p.method,e.name,d.name dev FROM punches p LEFT JOIN v_emp e ON e.code=p.code "
           "LEFT JOIN devices d ON d.id=p.device_id WHERE p.id>? AND p.id<=? ORDER BY p.id DESC LIMIT ")
    rows = db.q(sql + ("15" if since == 0 else "50"), (since, mx))
    pun = [{"id": r["id"], "time": r["ts"][11:19] if r["ts"][:10] == date.today().isoformat() else r["ts"][5:16], "code": r["code"],
            "name": r["name"] or r["code"], "device": r["dev"] or "يدوي", "method": payroll.method_label(r["method"])} for r in rows]
    devs = [{"id": d["id"], "name": d["name"], **devices.STATE.get(d["id"], {"state": "idle", "msg": "متوقف" if not d["enabled"] else "—"})}
            for d in db.q("SELECT * FROM devices")]
    return jsonify(punches=pun, max=mx, devices=devs)


# ------------------------------------------------------------------ الموظفون
@app.route("/employees")
@need("employees", "hr", "reports", "payroll")
def employees():
    q_, dept, st = request.args.get("q", "").strip(), request.args.get("dept", ""), request.args.get("st", "")
    sql, a = "SELECT * FROM v_emp WHERE 1=1", []
    if q_:
        sql += " AND (code LIKE ? OR name_ar LIKE ? OR name_en LIKE ? OR phone LIKE ? OR national_id LIKE ?)"
        a += ["%" + q_ + "%"] * 5
    if dept.isdigit():
        sql, a = sql + " AND dept_id=?", a + [int(dept)]
    if st in ("0", "1"):
        sql, a = sql + " AND active=?", a + [int(st)]
    sh = db.q("SELECT * FROM shifts")
    return render_template("employees.html", rows=db.q(sql + " ORDER BY CAST(code AS INTEGER), code", a), depts=db.q("SELECT * FROM departments ORDER BY name_ar"),
                           shift_names={s["id"]: s["name"] for s in sh}, q=q_, dept=dept, st=st, title="الموظفون")


@app.route("/employees/edit")
@need("employees")
def employee_edit():
    e = db.one("SELECT * FROM v_emp WHERE id=?", (request.args.get("id"),)) if request.args.get("id", "").isdigit() else None
    cur = set(str(e["auth_methods"]).split(",")) if e else set(payroll.METHODS)
    return render_template("employee.html", e=e, cur=cur, depts=db.q("SELECT * FROM departments ORDER BY name_ar"),
                           shifts=db.q("SELECT * FROM shifts ORDER BY id"), title="تعديل موظف" if e else "موظف جديد")


@app.post("/employees/save")
@need("employees")
def employees_save():
    f = request.form
    code, ar, en = f.get("code", "").strip(), f.get("name_ar", "").strip()[:80], f.get("name_en", "").strip()[:80]
    if not re.fullmatch(r"[\w.\-]{1,24}", code) or not (ar or en):
        flash("رقم المستخدم (أحرف/أرقام) والاسم (عربي أو إنجليزي) مطلوبان", "error")
        return redirect("/employees/edit" + ("?id=" + f["id"] if f.get("id") else ""))
    hire = f.get("hire_date", "")
    try:
        date.fromisoformat(hire) if hire else None
    except ValueError:
        hire = ""
    auth = ",".join(k for k in f.getlist("auth") if k in payroll.METHODS)
    vals = dict(name_ar=ar, name_en=en, dept_id=int(num(f.get("dept_id"), 0)) or None, job_title=f.get("job_title", "").strip()[:60],
                phone=f.get("phone", "").strip()[:30], email=f.get("email", "").strip()[:80], national_id=f.get("national_id", "").strip()[:30],
                hire_date=hire, notes=f.get("notes", "").strip()[:300], shift_id=int(num(f.get("shift_id"), 0)) or None,
                salary_type=f.get("salary_type") if f.get("salary_type") in payroll.SALARY_TYPES else "hourly",
                hourly_rate=num(f.get("hourly_rate")), base_salary=num(f.get("base_salary")), allowances=num(f.get("allowances")),
                auth_methods=auth, card_no=re.sub(r"\D", "", f.get("card_no", ""))[:12], device_privilege=14 if f.get("priv") == "14" else 0,
                active=1 if f.get("active") else 0)
    try:
        if f.get("id"):
            db.x("UPDATE employees SET %s WHERE id=?" % ",".join(k + "=?" for k in vals), list(vals.values()) + [int(f["id"])])
        else:
            room = emp_room()
            if room is not None and room <= 0:
                flash("وصلت للحد الأقصى للموظفين في ترخيصك (%d). تواصل مع المالك للترقية." % lic.limits()[0], "error")
                return redirect("/employees")
            vals["code"] = code
            db.x("INSERT INTO employees(%s) VALUES(%s)" % (",".join(vals), ",".join("?" * len(vals))), list(vals.values()))
        sec.audit(g.user["username"], "employee_save", "%s %s %s type=%s" % (code, ar, en, vals["salary_type"]))
        flash("تم الحفظ", "ok")
    except sqlite3.IntegrityError:
        flash("هذا الرقم مستخدم لموظف آخر", "error")
        return redirect("/employees/edit")
    return redirect("/employees")


# ------------------------------------------------------------------ الأقسام
@app.route("/departments")
@need("hr")
def departments():
    e = db.one("SELECT * FROM departments WHERE id=?", (request.args.get("edit"),)) if request.args.get("edit", "").isdigit() else None
    rows = db.q("SELECT d.*, (SELECT COUNT(*) FROM employees e WHERE e.dept_id=d.id) n FROM departments d ORDER BY name_ar")
    return render_template("departments.html", rows=rows, e=e, title="الأقسام")


@app.post("/departments/save")
@need("hr")
def departments_save():
    f = request.form
    ar = f.get("name_ar", "").strip()[:60]
    if not ar:
        flash("اسم القسم مطلوب", "error")
        return redirect("/departments")
    try:
        if f.get("id"):
            db.x("UPDATE departments SET name_ar=?,name_en=?,manager=? WHERE id=?", (ar, f.get("name_en", "").strip()[:60], f.get("manager", "").strip()[:60], int(f["id"])))
        else:
            db.x("INSERT INTO departments(name_ar,name_en,manager) VALUES(?,?,?)", (ar, f.get("name_en", "").strip()[:60], f.get("manager", "").strip()[:60]))
        sec.audit(g.user["username"], "department_save", ar)
        flash("تم الحفظ", "ok")
    except sqlite3.IntegrityError:
        flash("اسم القسم موجود", "error")
    return redirect("/departments")


@app.post("/departments/<int:did>/delete")
@need("hr")
def departments_delete(did):
    db.x("DELETE FROM departments WHERE id=?", (did,))
    sec.audit(g.user["username"], "department_delete", str(did))
    return redirect("/departments")


# ------------------------------------------------------------------ الإجازات والسلف
@app.route("/leaves")
@need("hr")
def leaves():
    rows = []
    for r in db.q("SELECT l.*, COALESCE(e.name, l.code) name FROM leaves l LEFT JOIN v_emp e ON e.code=l.code ORDER BY l.start DESC, l.id DESC LIMIT 300"):
        d = dict(r)
        d["days"] = (date.fromisoformat(r["end"]) - date.fromisoformat(r["start"])).days + 1
        rows.append(d)
    return render_template("leaves.html", rows=rows, emps=db.q("SELECT code,name FROM v_emp WHERE active=1 ORDER BY CAST(code AS INTEGER), code"), title="الإجازات")


@app.post("/leaves/save")
@need("hr")
def leaves_save():
    f = request.form
    try:
        s, e = date.fromisoformat(f.get("start", "")), date.fromisoformat(f.get("end", ""))
        if e < s or (e - s).days > 366:
            raise ValueError
    except ValueError:
        flash("تحقق من تاريخ البداية والنهاية", "error")
        return redirect("/leaves")
    if not db.one("SELECT 1 FROM employees WHERE code=?", (f.get("code", ""),)):
        flash("الموظف غير موجود", "error")
        return redirect("/leaves")
    kind = f.get("kind") if f.get("kind") in payroll.LEAVE_KINDS else "other"
    status = "pending" if f.get("status") == "pending" else "approved"
    db.x("INSERT INTO leaves(code,kind,start,end,status,note,by,created) VALUES(?,?,?,?,?,?,?,?)",
         (f["code"], kind, s.isoformat(), e.isoformat(), status, f.get("note", "")[:120], g.user["username"], datetime.now().strftime(TS_FMT)))
    sec.audit(g.user["username"], "leave_add", "%s %s %s→%s %s" % (f["code"], kind, s, e, status))
    flash("تم تسجيل الإجازة", "ok")
    return redirect("/leaves")


@app.post("/leaves/<int:lid>/status")
@need("hr")
def leaves_status(lid):
    st = request.form.get("st")
    if st in ("approved", "rejected"):
        db.x("UPDATE leaves SET status=? WHERE id=?", (st, lid))
        sec.audit(g.user["username"], "leave_" + st, str(lid))
    return redirect("/leaves")


@app.post("/leaves/<int:lid>/delete")
@need("hr")
def leaves_delete(lid):
    db.x("DELETE FROM leaves WHERE id=?", (lid,))
    sec.audit(g.user["username"], "leave_delete", str(lid))
    return redirect("/leaves")


@app.route("/advances")
@need("hr")
def advances():
    rows = db.q("SELECT a.*, COALESCE(e.name, a.code) name FROM advances a LEFT JOIN v_emp e ON e.code=a.code ORDER BY a.id DESC LIMIT 300")
    return render_template("advances.html", rows=rows, emps=db.q("SELECT code,name FROM v_emp WHERE active=1 ORDER BY CAST(code AS INTEGER), code"),
                           month=date.today().strftime("%Y-%m"), title="السلف")


@app.post("/advances/save")
@need("hr")
def advances_save():
    f = request.form
    sm = f.get("start_month", "")
    amount, months = num(f.get("amount")), int(num(f.get("months"), 1, 1, 60))
    if amount <= 0 or not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", sm) or not db.one("SELECT 1 FROM employees WHERE code=?", (f.get("code", ""),)):
        flash("تحقق من الموظف والمبلغ والشهر", "error")
        return redirect("/advances")
    db.x("INSERT INTO advances(code,amount,start_month,months,note,by,created) VALUES(?,?,?,?,?,?,?)",
         (f["code"], amount, sm, months, f.get("note", "")[:120], g.user["username"], datetime.now().strftime(TS_FMT)))
    sec.audit(g.user["username"], "advance_add", "%s %.2f x%d from %s" % (f["code"], amount, months, sm))
    flash("تم تسجيل السلفة", "ok")
    return redirect("/advances")


@app.post("/advances/<int:aid>/delete")
@need("hr")
def advances_delete(aid):
    db.x("DELETE FROM advances WHERE id=?", (aid,))
    sec.audit(g.user["username"], "advance_delete", str(aid))
    return redirect("/advances")


# ------------------------------------------------------------------ الورديات والعطل
@app.route("/shifts")
@need("shifts")
def shifts():
    e = db.one("SELECT * FROM shifts WHERE id=?", (request.args.get("edit"),)) if request.args.get("edit", "").isdigit() else None
    rows = []
    for r in db.q("SELECT s.*, (SELECT COUNT(*) FROM employees e WHERE e.shift_id=s.id) n FROM shifts s ORDER BY id"):
        d = dict(r)
        d["overnight"] = payroll.geom(r)[2]
        rows.append(d)
    return render_template("shifts.html", rows=rows, e=e, days=list(enumerate(payroll.DAYS_AR)), enabled=db.get("shifts_enabled", "1") == "1", title="الورديات")


@app.post("/shifts/system")
@need("shifts")
def shifts_system():
    on = "1" if request.form.get("on") == "1" else "0"
    db.put("shifts_enabled", on)
    sec.audit(g.user["username"], "shifts_system", on)
    flash("تم تفعيل نظام الورديات" if on == "1" else "تم تعطيل نظام الورديات: يُطبَّق دوام واحد على الجميع", "ok")
    return redirect("/shifts")


@app.post("/shifts/save")
@need("shifts")
def shifts_save():
    f = request.form
    ok = all(re.fullmatch(r"([01]\d|2[0-3]):[0-5]\d", f.get(k, "")) for k in ("start", "end")) and f.get("start") != f.get("end")
    if not f.get("name", "").strip() or not ok:
        flash("تحقق من الاسم والأوقات (البداية والنهاية يجب ألا تتساويا)", "error")
        return redirect("/shifts")
    wk = ",".join(sorted({w for w in f.getlist("wk") if w in "0123456"}))
    vals = (f["name"].strip()[:60], f.get("name_en", "").strip()[:60], f["start"], f["end"], int(num(f.get("grace"), 0)), int(num(f.get("brk"), 0)),
            num(f.get("ot"), 1.5, 1, 5), wk, 1 if f.get("active") else 0)
    if f.get("id"):
        db.x("UPDATE shifts SET name=?,name_en=?,start=?,end=?,grace_min=?,break_min=?,ot_mult=?,weekend=?,active=? WHERE id=?", vals + (int(f["id"]),))
    else:
        db.x("INSERT INTO shifts(name,name_en,start,end,grace_min,break_min,ot_mult,weekend,active) VALUES(?,?,?,?,?,?,?,?,?)", vals)
    sec.audit(g.user["username"], "shift_save", vals[0])
    flash("تم الحفظ", "ok")
    return redirect("/shifts")


@app.post("/shifts/<int:sid>/toggle")
@need("shifts")
def shifts_toggle(sid):
    s = db.one("SELECT * FROM shifts WHERE id=?", (sid,))
    if not s:
        abort(404)
    if s["active"] and db.one("SELECT COUNT(*) c FROM shifts WHERE active=1")["c"] <= 1:
        flash("يجب بقاء وردية واحدة مفعّلة على الأقل", "error")
    else:
        db.x("UPDATE shifts SET active=? WHERE id=?", (0 if s["active"] else 1, sid))
        sec.audit(g.user["username"], "shift_toggle", "%s -> %d" % (s["name"], 0 if s["active"] else 1))
    return redirect("/shifts")


@app.post("/shifts/<int:sid>/delete")
@need("shifts")
def shifts_delete(sid):
    if db.one("SELECT COUNT(*) c FROM shifts")["c"] <= 1:
        flash("يجب بقاء وردية واحدة على الأقل", "error")
    else:
        db.x("DELETE FROM shifts WHERE id=?", (sid,))
        sec.audit(g.user["username"], "shift_delete", str(sid))
    return redirect("/shifts")


@app.route("/holidays", methods=["GET", "POST"])
@need("shifts")
def holidays():
    if request.method == "POST":
        d = request.form.get("day", "")
        try:
            date.fromisoformat(d)
            db.x("INSERT OR REPLACE INTO holidays(day,name) VALUES(?,?)", (d, request.form.get("name", "").strip()[:80]))
            sec.audit(g.user["username"], "holiday_add", d)
        except ValueError:
            flash("تاريخ غير صالح", "error")
        return redirect("/holidays")
    return render_template("holidays.html", rows=db.q("SELECT * FROM holidays ORDER BY day DESC"), title="العطل")


@app.post("/holidays/delete")
@need("shifts")
def holidays_delete():
    db.x("DELETE FROM holidays WHERE day=?", (request.form.get("day", ""),))
    return redirect("/holidays")


# ------------------------------------------------------------------ الأجهزة
@app.route("/devices")
@need("devices")
def devices_page():
    e = db.one("SELECT * FROM devices WHERE id=?", (request.args.get("edit"),)) if request.args.get("edit", "").isdigit() else None
    return render_template("devices.html", rows=db.q("SELECT * FROM devices ORDER BY id"), e=e, st=devices.STATE, title="الأجهزة")


@app.post("/devices/save")
@need("devices")
def devices_save():
    f = request.form
    if not f.get("name", "").strip() or not re.fullmatch(r"[A-Za-z0-9._\-]{1,100}", f.get("ip", "").strip()):
        flash("تحقق من الاسم وعنوان الـ IP", "error")
        return redirect("/devices")
    vals = (f["name"].strip()[:60], f["ip"].strip(), int(num(f.get("port"), 4370, 1, 65535)), int(num(f.get("password"), 0, 0, 999999999)),
            1 if f.get("enabled") else 0, 1 if f.get("live") else 0)
    if f.get("id"):
        db.x("UPDATE devices SET name=?,ip=?,port=?,password=?,enabled=?,live=? WHERE id=?", vals + (int(f["id"]),))
    else:
        mxd = lic.limits()[1]
        if mxd and db.one("SELECT COUNT(*) c FROM devices")["c"] >= mxd:
            flash("وصلت للحد الأقصى لعدد الأجهزة في ترخيصك (%d)." % mxd, "error")
            return redirect("/devices")
        db.x("INSERT INTO devices(name,ip,port,password,enabled,live) VALUES(?,?,?,?,?,?)", vals)
    sec.audit(g.user["username"], "device_save", "%s %s" % (vals[0], vals[1]))
    devices.reconcile()
    flash("تم الحفظ", "ok")
    return redirect("/devices")


@app.post("/devices/<int:did>/delete")
@need("devices")
def devices_delete(did):
    db.x("UPDATE devices SET enabled=0 WHERE id=?", (did,))
    devices.reconcile()
    db.x("DELETE FROM devices WHERE id=?", (did,))
    sec.audit(g.user["username"], "device_delete", str(did))
    return redirect("/devices")


@app.post("/devices/<int:did>/test")
@need("devices")
def devices_test(did):
    try:
        return jsonify(steps=devices.test_connection(did))
    except Exception as e:
        return jsonify(error=str(e))


@app.post("/devices/<int:did>/collect")
@need("devices")
def devices_collect(did):
    try:
        r = devices.collect(did)
        sec.audit(g.user["username"], "collect", "device %d new=%d" % (did, r["new"]))
        flash("تم الجمع: %d سجل جديد من أصل %d، %d مستخدم (%s ث)" % (r["new"], r["total"], r["users"], r["seconds"]), "ok")
    except Exception as e:
        flash("فشل الجمع: %s" % e, "error")
    return redirect("/devices")


@app.post("/devices/<int:did>/pull")
@need("devices")
def devices_pull(did):
    try:
        r = devices.pull_users(did)
        sec.audit(g.user["username"], "pull_users", "device %d new=%d upd=%d" % (did, r["new"], r["updated"]))
        flash("تم سحب %d مستخدم: %d جديد، %d محدّث" % (r["total"], r["new"], r["updated"]), "ok")
        if r.get("skipped"):
            flash("لم يُضَف %d مستخدم لأن ترخيصك يسمح بـ %d موظف فقط" % (r["skipped"], lic.limits()[0]), "error")
    except Exception as e:
        flash("فشل سحب المستخدمين: %s" % e, "error")
    return redirect("/devices")


@app.post("/devices/<int:did>/push")
@need("devices")
def devices_push(did):
    try:
        r = devices.push_users(did)
        sec.audit(g.user["username"], "push_users", "device %d sent=%d skipped=%d" % (did, r["sent"], len(r["skipped"])))
        flash("تم إرسال %d موظف إلى الجهاز%s" % (r["sent"], (" (تخطّي %d: رقمهم غير رقمي أو أكبر من 65535)" % len(r["skipped"])) if r["skipped"] else ""), "ok")
    except Exception as e:
        flash("فشل الإرسال: %s" % e, "error")
    return redirect("/devices")


@app.post("/devices/collect_all")
@need("devices")
def devices_collect_all():
    new = fails = 0
    for d in db.q("SELECT id FROM devices WHERE enabled=1"):
        try:
            new += devices.collect(d["id"])["new"]
        except Exception:
            fails += 1
    sec.audit(g.user["username"], "collect_all", "new=%d fails=%d" % (new, fails))
    flash("تم جمع %d سجل جديد%s" % (new, " (فشل %d جهاز)" % fails if fails else ""), "error" if fails else "ok")
    return redirect("/live")


@app.post("/devices/<int:did>/settime")
@need("devices")
def devices_settime(did):
    try:
        devices.set_time(did)
        sec.audit(g.user["username"], "set_time", str(did))
        flash("تم ضبط وقت الجهاز على وقت الكمبيوتر", "ok")
    except Exception as e:
        flash("فشل ضبط الوقت: %s" % e, "error")
    return redirect("/devices")


# ------------------------------------------------------------------ البصمات وطرق التسجيل
@app.route("/punches")
@need("punches")
def punches():
    d2 = request.args.get("d2") or date.today().isoformat()
    d1 = request.args.get("d1") or (date.today() - timedelta(days=7)).isoformat()
    code = request.args.get("code", "").strip()
    sql = ("SELECT p.*, e.name, e.auth_methods, d.name dev FROM punches p LEFT JOIN v_emp e ON e.code=p.code LEFT JOIN devices d ON d.id=p.device_id "
           "WHERE p.ts>=? AND p.ts<?")
    try:
        a = [d1 + " 00:00:00", (date.fromisoformat(d2) + timedelta(days=1)).isoformat() + " 00:00:00"]
        date.fromisoformat(d1)
    except ValueError:
        flash("تاريخ غير صالح", "error")
        return redirect("/punches")
    if code:
        sql, a = sql + " AND p.code=?", a + [code]
    rows = []
    for r in db.q(sql + " ORDER BY p.ts DESC LIMIT 500", a):
        d = dict(r)
        cat = payroll.method_cat(r["method"])
        d["mlabel"], d["micon"] = payroll.method_label(r["method"]), MICON.get(cat, "fingerprint")
        d["unauth"] = cat in payroll.METHODS and r["auth_methods"] is not None and cat not in str(r["auth_methods"]).split(",")
        rows.append(d)
    return render_template("punches.html", rows=rows, d1=d1, d2=d2, code=code, title="البصمات")


@app.post("/punches/add")
@need("punches")
def punches_add():
    code = request.form.get("code", "").strip()
    try:
        ts = datetime.strptime(request.form.get("ts", ""), "%Y-%m-%dT%H:%M").strftime(TS_FMT)
    except ValueError:
        flash("صيغة الوقت غير صحيحة", "error")
        return redirect("/punches")
    if not db.one("SELECT 1 FROM employees WHERE code=?", (code,)):
        flash("لا يوجد موظف بهذا الرقم", "error")
        return redirect("/punches")
    db.insert_punches([(0, code, ts, -1, 0, "manual")])
    sec.audit(g.user["username"], "punch_manual", "%s %s" % (code, ts))
    flash("تمت إضافة البصمة", "ok")
    return redirect("/punches")


@app.route("/biometrics")
@need("devices")
def biometrics():
    since = (datetime.now() - timedelta(days=30)).strftime(TS_FMT)
    usage, unauth = {}, 0
    for r in db.q("SELECT p.method, e.auth_methods FROM punches p LEFT JOIN employees e ON e.code=p.code WHERE p.ts>=?", (since,)):
        cat = payroll.method_cat(r["method"])
        usage[cat] = usage.get(cat, 0) + 1
        if cat in payroll.METHODS and r["auth_methods"] is not None and cat not in r["auth_methods"].split(","):
            unauth += 1
    rows = db.q("SELECT id,code,name_ar,name_en,auth_methods FROM employees WHERE active=1 ORDER BY CAST(code AS INTEGER), code")
    return render_template("biometrics.html", rows=rows, usage=usage, unauth=unauth, title="طرق التسجيل")


@app.post("/biometrics/save")
@need("devices")
def biometrics_save():
    n = 0
    with db.tx() as c:
        for i in request.form.getlist("ids"):
            if i.isdigit():
                val = ",".join(k for k in request.form.getlist("m" + i) if k in payroll.METHODS)
                c.execute("UPDATE employees SET auth_methods=? WHERE id=?", (val, int(i)))
                n += 1
    sec.audit(g.user["username"], "biometrics_save", "%d employees" % n)
    flash("تم حفظ صلاحيات طرق التسجيل", "ok")
    return redirect("/biometrics")


# ------------------------------------------------------------------ التقارير والتصدير
def _send(data, name, kind):
    mt = "application/pdf" if kind == "pdf" else "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
    return send_file(io.BytesIO(data), as_attachment=True, download_name=name, mimetype=mt)


def _emp_data(code, month):
    emp = db.one("SELECT * FROM v_emp WHERE code=?", (code,))
    if not emp:
        abort(404)
    d1, d2 = payroll.month_bounds(month)
    rows = payroll.employee_days(emp, d1, d2)
    return emp, rows, payroll.totals(rows)


@app.route("/report")
@need("reports")
def report():
    month, emps = month_arg(), db.q("SELECT code,name FROM v_emp ORDER BY CAST(code AS INTEGER), code")
    sel = request.args.get("emp") or (emps[0]["code"] if emps else "")
    rows = t = None
    if sel and any(e["code"] == sel for e in emps):
        _, rows, t = _emp_data(sel, month)
    return render_template("report.html", emps=emps, sel=sel, month=month, rows=rows, t=t, title="تقرير الدوام")


@app.route("/report/export")
@need("export")
def report_export():
    month, code, fmt = month_arg(), request.args.get("emp", ""), request.args.get("fmt", "xlsx")
    emp, rows, t = _emp_data(code, month)
    sec.audit(g.user["username"], "export", "%s %s %s" % (fmt, code, month))
    fn = exports.employee_pdf if fmt == "pdf" else exports.employee_xlsx
    return _send(fn(emp, month, rows, t), "attendance_%s_%s.%s" % (code, month, "pdf" if fmt == "pdf" else "xlsx"), fmt)


@app.route("/report/export_all")
@need("export")
def report_export_all():
    month, fmt = month_arg(), request.args.get("fmt", "xlsx")
    fn = exports.employee_pdf if fmt == "pdf" else exports.employee_xlsx
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for e in db.q("SELECT code FROM employees WHERE active=1"):
            emp, rows, t = _emp_data(e["code"], month)
            z.writestr("attendance_%s_%s.%s" % (re.sub(r"[^\w.\-]", "_", e["code"]), month, "pdf" if fmt == "pdf" else "xlsx"), fn(emp, month, rows, t))
    sec.audit(g.user["username"], "export_all", "%s %s" % (fmt, month))
    return send_file(io.BytesIO(buf.getvalue()), as_attachment=True, download_name="attendance_all_%s.zip" % month, mimetype="application/zip")


# ------------------------------------------------------------------ الرواتب
@app.route("/payroll")
@need("payroll")
def payroll_page():
    month = month_arg()
    pays, run = payroll.payroll(month)
    return render_template("payroll.html", month=month, pays=pays, run=run, total=sum(p["net"] for p in pays), currency=db.get("currency"), title="الرواتب")


@app.route("/payroll/export")
@need("payroll")
def payroll_export():
    if "export" not in g.perms:
        abort(403)
    month, fmt = month_arg(), request.args.get("fmt", "xlsx")
    pays, _ = payroll.payroll(month)
    sec.audit(g.user["username"], "payroll_export", "%s %s" % (fmt, month))
    return _send((exports.payroll_pdf if fmt == "pdf" else exports.payroll_xlsx)(month, pays), "payroll_%s.%s" % (month, "pdf" if fmt == "pdf" else "xlsx"), fmt)


@app.route("/payslip/<code>")
@need("payroll")
def payslip(code):
    if "export" not in g.perms:
        abort(403)
    month = month_arg()
    pays, _ = payroll.payroll(month, only_code=code)
    if not pays:
        abort(404)
    sec.audit(g.user["username"], "payslip", "%s %s" % (code, month))
    return _send(exports.payslip_pdf(pays[0], month), "payslip_%s_%s.pdf" % (re.sub(r"[^\w.\-]", "_", code), month), "pdf")


@app.route("/payroll/adjust/<code>", methods=["GET", "POST"])
@need("payroll")
def payroll_adjust(code):
    emp = db.one("SELECT * FROM v_emp WHERE code=?", (code,))
    month = month_arg() if request.method == "GET" else request.args.get("month", date.today().strftime("%Y-%m"))
    if not emp:
        abort(404)
    if not re.fullmatch(r"\d{4}-(0[1-9]|1[0-2])", month) or db.one("SELECT 1 FROM payroll_runs WHERE month=?", (month,)):
        flash("الشهر معتمد أو غير صالح. أعد فتحه أولاً لتعديل المكافآت والخصومات.", "error")
        return redirect("/payroll")
    if request.method == "POST":
        db.x("INSERT INTO adjustments(code,month,bonus,deduction,note) VALUES(?,?,?,?,?) ON CONFLICT(code,month) DO UPDATE SET "
             "bonus=excluded.bonus,deduction=excluded.deduction,note=excluded.note",
             (code, month, num(request.form.get("bonus")), num(request.form.get("ded")), request.form.get("note", "")[:120]))
        sec.audit(g.user["username"], "adjust", "%s %s" % (code, month))
        return redirect("/payroll?month=" + month)
    return render_template("adjust.html", emp=emp, month=month, a=db.one("SELECT * FROM adjustments WHERE code=? AND month=?", (code, month)), title="مكافأة / خصم")


@app.post("/payroll/approve")
@need("payroll_approve")
def payroll_approve():
    month = month_arg()
    n = payroll.approve(month, g.user["username"])
    sec.audit(g.user["username"], "payroll_approve", "%s employees=%d" % (month, n))
    flash("تم اعتماد رواتب %s (%d موظف) وتجميدها" % (month, n), "ok")
    return redirect("/payroll?month=" + month)


@app.post("/payroll/pay")
@need("payroll_approve")
def payroll_pay():
    month = month_arg()
    db.x("UPDATE payroll_runs SET status='paid', paid_at=? WHERE month=?", (datetime.now().strftime(TS_FMT), month))
    sec.audit(g.user["username"], "payroll_paid", month)
    return redirect("/payroll?month=" + month)


@app.post("/payroll/reopen")
@need("payroll_approve")
def payroll_reopen():
    month = month_arg()
    db.x("DELETE FROM payroll_runs WHERE month=?", (month,))
    sec.audit(g.user["username"], "payroll_reopen", month)
    flash("أُعيد فتح الشهر", "ok")
    return redirect("/payroll?month=" + month)


# ------------------------------------------------------------------ المستخدمون
@app.route("/users")
@need("users")
def users():
    e = db.one("SELECT * FROM users WHERE id=?", (request.args.get("edit"),)) if request.args.get("edit", "").isdigit() else None
    cur = sec.user_perms(e) if e else set(sec.ROLES["viewer"][1])
    return render_template("users.html", rows=db.q("SELECT * FROM users ORDER BY id"), e=e, roles=sec.ROLES, perms=sec.PERMS, cur=cur, title="المستخدمون")


@app.post("/users/save")
@need("users")
def users_save():
    f = request.form
    role = f.get("role") if f.get("role") in sec.ROLES else "viewer"
    perms = ",".join(p for p in f.getlist("perm") if p in sec.PERMS)
    active = 1 if f.get("active") else 0
    pw, fn = f.get("password", ""), f.get("full_name", "").strip()[:60]
    if f.get("id"):
        uid = int(f["id"])
        tgt = db.one("SELECT * FROM users WHERE id=?", (uid,))
        if not tgt:
            abort(404)
        admins_left = db.one("SELECT COUNT(*) c FROM users WHERE role='admin' AND active=1 AND id<>?", (uid,))["c"]
        if (role != "admin" or not active) and tgt["role"] == "admin" and admins_left == 0:
            flash("لا يمكن إزالة آخر مدير نظام فعّال", "error")
            return redirect("/users")
        if uid == g.user["id"] and not active:
            flash("لا يمكنك إيقاف حسابك الحالي", "error")
            return redirect("/users")
        if pw:
            err = sec.strong_enough(pw, tgt["username"])
            if err:
                flash(err, "error")
                return redirect("/users?edit=%d" % uid)
            db.x("UPDATE users SET pass_hash=? WHERE id=?", (sec.hash_pw(pw), uid))
        db.x("UPDATE users SET full_name=?,role=?,perms=?,active=? WHERE id=?", (fn, role, perms, active, uid))
        sec.audit(g.user["username"], "user_edit", "%s role=%s perms=%s active=%d" % (tgt["username"], role, perms, active))
    else:
        u = f.get("username", "").strip()
        err = "" if re.fullmatch(r"[\w.\-]{3,32}", u) else "اسم المستخدم 3-32 حرفاً"
        err = err or sec.strong_enough(pw, u)
        if err:
            flash(err, "error")
            return redirect("/users")
        try:
            db.x("INSERT INTO users(username,full_name,pass_hash,role,perms,active,created) VALUES(?,?,?,?,?,?,?)",
                 (u, fn, sec.hash_pw(pw), role, perms, active, datetime.now().strftime(TS_FMT)))
            sec.audit(g.user["username"], "user_add", "%s role=%s" % (u, role))
        except sqlite3.IntegrityError:
            flash("اسم المستخدم موجود", "error")
            return redirect("/users")
    flash("تم الحفظ", "ok")
    return redirect("/users")


# ------------------------------------------------------------------ نسخ احتياطي / تدقيق / حماية / إعدادات
@app.route("/backup")
@need("backup")
def backup_page():
    return render_template("backup.html", autos=backup.list_auto(), folder=BACKUP_DIR, title="النسخ الاحتياطي")


@app.post("/backup/create")
@need("backup")
def backup_create():
    pw = request.form.get("pw", "")
    if len(pw) < 8:
        flash("كلمة سر النسخة 8 أحرف على الأقل", "error")
        return redirect("/backup")
    sec.audit(g.user["username"], "backup_create", "")
    name = "zkattendance_%s.zkb" % datetime.now().strftime("%Y%m%d_%H%M")
    return send_file(io.BytesIO(backup.make_encrypted(pw)), as_attachment=True, download_name=name, mimetype="application/octet-stream")


@app.post("/backup/restore")
@need("backup")
def backup_restore():
    f = request.files.get("f")
    try:
        if not f:
            raise ValueError("اختر ملف النسخة")
        backup.restore_encrypted(f.read(), request.form.get("pw", ""))
        sec.audit("-", "backup_restore", "by %s" % g.user["username"])
        flash("تمت الاستعادة بنجاح. سجّل الدخول من جديد.", "ok")
        session.clear()
        return redirect("/login")
    except Exception as e:
        flash("فشلت الاستعادة: %s" % e, "error")
        return redirect("/backup")


@app.post("/backup/restore_auto")
@need("backup")
def backup_restore_auto():
    try:
        backup.restore_auto(request.form.get("name", ""))
        sec.audit("-", "backup_restore_auto", "%s by %s" % (request.form.get("name", ""), g.user["username"]))
        flash("تمت الاستعادة. سجّل الدخول من جديد.", "ok")
        session.clear()
        return redirect("/login")
    except Exception as e:
        flash("فشلت الاستعادة: %s" % e, "error")
        return redirect("/backup")


@app.route("/audit")
@need("audit")
def audit_page():
    ok, bad = sec.verify_audit()
    return render_template("audit.html", rows=db.q("SELECT * FROM audit ORDER BY id DESC LIMIT 300"), ok=ok, bad=bad, title="سجل التدقيق")


@app.route("/security")
@need("settings")
def security_page():
    ok_audit, bad = sec.verify_audit()
    try:
        enc = open(db.DB_PATH, "rb").read(len(db.MAGIC)) == db.MAGIC
    except OSError:
        enc = False
    day = (datetime.now() - timedelta(days=1)).strftime(TS_FMT)
    fails = db.one("SELECT COUNT(*) c FROM audit WHERE action='login_failed' AND ts>=?", (day,))["c"]
    st = lic.status()
    checks = [
        (enc, "قاعدة البيانات مشفّرة (AES-256)", "ملف القاعدة: %s (%s KB). مشفّر بالكامل ولا يُفتح إلا بكود قاعدة البيانات الصادر لهذا الجهاز." % (db.DB_PATH, (os.path.getsize(db.DB_PATH) // 1024) if os.path.exists(db.DB_PATH) else 0)),
        (True, "البرنامج محلي فقط", "الخادم يستمع على 127.0.0.1 ويرفض أي اتصال أو Host خارجي. لا منفذ مفتوح على الشبكة."),
        (ok_audit, "سجل التدقيق سليم" if ok_audit else "سجل التدقيق مُعدَّل!", "كل إجراء مسجّل في سلسلة تجزئة؛ أي تعديل يدوي يُكتشف."),
        (st[0], "الترخيص صالح" if st[0] else "الترخيص غير صالح", "مرتبط برقم هذا الجهاز وموقّع بمفتاح المالك الخاص."),
        (fails < 10, "محاولات الدخول الفاشلة (24 ساعة): %d" % fails, "5 محاولات فاشلة تقفل الحساب 5 دقائق."),
        (bool(backup.list_auto()), "نسخ احتياطي يومي", "نسخ مشفّرة تلقائياً (آخر 14 يوماً) + نسخ يدوية بكلمة سر."),
        (True, "حماية المتصفح", "CSRF، كوكيز HttpOnly + SameSite=Strict، سياسة CSP صارمة، منع التضمين في إطارات."),
        (int(db.get("idle_minutes", "60") or 60) <= 120, "إغلاق الجلسة عند الخمول: %s دقيقة" % db.get("idle_minutes", "60"), "تُغلق الجلسة تلقائياً، وتتغير مفاتيح الجلسات مع كل تشغيل."),
    ]
    return render_template("security.html", checks=checks, mid=lic.machine_id(), lic=st, remembered=os.path.exists(vault.VAULT_PATH), title="مركز الحماية")


@app.post("/security/forget")
@need("settings")
def security_forget():
    vault.forget()
    sec.audit(g.user["username"], "vault_forget", "")
    flash("لن يتذكّر البرنامج الكود بعد الآن", "ok")
    return redirect("/security")


@app.route("/settings", methods=["GET", "POST"])
def settings():
    if request.method == "POST":
        if "settings" not in g.perms:
            abort(403)
        f = request.form
        db.put("company", f.get("company", "")[:80]); db.put("currency", f.get("currency", "")[:8])
        for k, lo, hi, d in (("auto_sync_min", 5, 1440, 60), ("min_gap_min", 1, 600, 5), ("ot_min_minutes", 0, 600, 15), ("idle_minutes", 5, 1440, 60),
                             ("month_days", 20, 31, 30)):
            db.put(k, int(num(f.get(k), d, lo, hi)))
        for k, hi in (("insurance_pct", 50), ("tax_pct", 60)):
            db.put(k, round(num(f.get(k), 0, 0, hi), 2))
        db.put("strict_methods", "1" if f.get("strict_methods") else "0")
        db.put("late_deduct", "1" if f.get("late_deduct") else "0")
        sec.audit(g.user["username"], "settings", "")
        flash("تم الحفظ", "ok")
        return redirect("/settings")
    return render_template("settings.html", s={r["key"]: r["value"] for r in db.q("SELECT * FROM settings")}, title="الإعدادات")


@app.post("/shutdown")
@need("settings")
def shutdown():
    sec.audit(g.user["username"], "shutdown", "")
    db.flush(force=True)
    threading.Timer(0.7, lambda: (db.flush(force=True), os._exit(0))).start()
    return render_template("error.html", code="تم", msg="تم إيقاف البرنامج. يمكنك إغلاق هذه الصفحة.")
