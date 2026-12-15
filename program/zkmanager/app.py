import csv, hmac, io, secrets, time
from calendar import monthrange
from datetime import date, datetime
from flask import Flask, Response, abort, flash, redirect, render_template, request, session
from jinja2 import DictLoader
from markupsafe import Markup
from zkapp import brand, licformat as lf
from . import store, ui

VERSION = "1.0.0"
IDLE_LOCK = 15 * 60
app = Flask(__name__)
app.jinja_env.loader = DictLoader(ui.T)
app.secret_key = secrets.token_bytes(32)
app.config.update(SESSION_COOKIE_HTTPONLY=True, SESSION_COOKIE_SAMESITE="Strict", SESSION_COOKIE_NAME="zkm_session", MAX_CONTENT_LENGTH=20 * 1024 * 1024)
V = store.Vault()
STATE = {"last_ping": 0.0, "seen": False, "bye": 0.0, "last_act": time.time(), "fails": 0, "block_until": 0.0,
         "unl": set()}          # 100.37.1: رموز الجلسات التي فتحت الخزنة بكلمة السر (الفتح لم يعد عاماً لكل من يصل للمنفذ)
UNL_MAX = 8


def ceq(a, b):
    """100.37.1: مقارنة ثابتة الزمن كبايتات — نص غير ASCII كان يرمي TypeError (خطأ 500)."""
    return hmac.compare_digest(str(a or "").encode("utf-8"), str(b or "").encode("utf-8"))


def bind_unlock():
    """100.37.1: يربط فتح الخزنة بجلسة هذا المتصفح فقط."""
    tok = secrets.token_hex(16)
    if len(STATE["unl"]) >= UNL_MAX:
        STATE["unl"].clear()
    STATE["unl"].add(tok); session["unl"] = tok


def unlocked_here():
    """الخزنة مفتوحة ولهذه الجلسة تحديداً. قبل 100.37.1 كان V.unlocked عاماً: أي عملية/مستخدم آخر على نفس الجهاز
    يفتح http://127.0.0.1:PORT بعد أن فتح المالك الخزنة يرى العملاء وينزّل النسخة الاحتياطية وأكواد التفعيل."""
    if not V.unlocked:
        return False
    tok = session.get("unl") or ""
    return bool(tok) and any(ceq(tok, t) for t in list(STATE["unl"]))


def lock_vault():
    V.lock(); STATE["unl"].clear()
STL = {"active": "ساري", "soon": "قريب الانتهاء", "expired": "منتهي", "archived": "مؤرشف"}


def csrf_token():
    if "_csrf" not in session:
        session["_csrf"] = secrets.token_hex(16)
    return session["_csrf"]


app.jinja_env.globals.update(csrf_token=csrf_token, nav=ui.NAV, icons=ui.ICONS, version=VERSION, feats=lf.FEATURES, presets=lf.PRESETS,
                             csrf=lambda: Markup('<input type="hidden" name="_csrf" value="%s">' % csrf_token()))


def page(name, title, shell=True, **kw):
    return render_template(name, title=title, shell=shell, **kw)


@app.before_request
def gate():
    host = (request.host or "").rsplit(":", 1)[0].lower().strip("[]")
    if host not in ("127.0.0.1", "localhost", "::1") or request.remote_addr not in ("127.0.0.1", "::1", None):
        abort(400)
    if request.path.startswith("/static/"):
        return
    if request.method == "POST" and request.path != "/api/bye":
        tok = request.form.get("_csrf") or request.headers.get("X-ZKM") or ""
        if not tok or not ceq(tok, session.get("_csrf", "")):                 # 100.37.1: كبايتات
            abort(400)
    if request.path in ("/api/ping", "/api/bye", "/api/id"):
        return
    if V.unlocked and time.time() - STATE["last_act"] > IDLE_LOCK:
        lock_vault()
    if not store.initialized():
        STATE["last_act"] = time.time()
        return None if request.path == "/setup" else redirect("/setup")
    if request.path == "/setup":
        return redirect("/")
    if not unlocked_here():                                             # 100.37.1: الفتح مربوط بالجلسة لا عام
        return None if request.path == "/unlock" else redirect("/unlock")
    STATE["last_act"] = time.time()                                     # 100.37.1: نشاط الجلسة المفتوحة فقط يؤخر القفل التلقائي
    if request.path == "/unlock":
        return redirect("/")


@app.after_request
def headers(r):
    r.headers["Content-Security-Policy"] = ("default-src 'self'; img-src 'self' data:; style-src 'self' 'unsafe-inline'; script-src 'self'; "
                                            "frame-ancestors 'none'; form-action 'self'; base-uri 'none'; object-src 'none'")
    r.headers["X-App"] = "ZKLicenseManager"
    r.headers["X-Frame-Options"] = "DENY"
    r.headers["X-Content-Type-Options"] = "nosniff"
    r.headers["Referrer-Policy"] = "no-referrer"
    if not request.path.startswith("/static/"):
        r.headers["Cache-Control"] = "no-store"
    return r


# ------------------------------------------------------------------ ملفات ثابتة + نبض الحياة
@app.route("/static/app.css")
def s_css():
    return Response(ui.CSS, mimetype="text/css")


@app.route("/static/app.js")
def s_js():
    return Response(ui.JS, mimetype="application/javascript")


@app.route("/static/logo.jpg")
def s_logo():
    return Response(brand.LOGO_JPG, mimetype="image/jpeg", headers={"Cache-Control": "max-age=86400"})


@app.route("/static/favicon.ico")
def s_fav():
    return Response(brand.FAVICON, mimetype="image/png", headers={"Cache-Control": "max-age=86400"})


@app.route("/api/id")
def api_id():
    return "ZKLicenseManager"


@app.post("/api/ping")
def api_ping():
    STATE.update(last_ping=time.time(), seen=True, bye=0.0)
    return "", 204


@app.post("/api/bye")
def api_bye():
    if ceq(request.args.get("t", ""), session.get("_csrf", "-")):          # 100.37.1: كبايتات
        STATE["bye"] = time.time()
    return "", 204


# ------------------------------------------------------------------ دخول
@app.route("/setup", methods=["GET", "POST"])
def setup():
    if request.method == "POST":
        pw, pw2 = request.form.get("pw", ""), request.form.get("pw2", "")
        if pw != pw2:
            flash("كلمتا السر غير متطابقتين", "error")
        else:
            try:
                V.create(pw)
                bind_unlock()                                           # 100.37.1
                flash("تم إنشاء مفتاحك الخاص. احفظ نسخة احتياطية من «الإعدادات».", "ok")
                return redirect("/")
            except ValueError as e:
                flash(str(e), "error")
    return page("setup.html", "الإعداد الأول", shell=False)


@app.route("/unlock", methods=["GET", "POST"])
def unlock():
    if request.method == "POST":
        if time.time() < STATE["block_until"]:
            flash("محاولات كثيرة. انتظر %d ثانية." % (STATE["block_until"] - time.time()), "error")
        else:
            try:
                V.unlock(request.form.get("pw", ""))
                bind_unlock()                                           # 100.37.1: هذه الجلسة فقط
                STATE["fails"] = 0; STATE["last_act"] = time.time()
                return redirect("/")
            except store.BadPassword:
                STATE["fails"] += 1
                if STATE["fails"] >= 5:
                    STATE.update(fails=0, block_until=time.time() + 60)
                flash("كلمة السر غير صحيحة", "error")
    return page("unlock.html", "دخول", shell=False)


@app.route("/lock")
def lock():
    lock_vault()
    return redirect("/unlock")


# ------------------------------------------------------------------ لوحة التحكم
def _days(c):
    return (date.fromisoformat(c["exp"]) - date.today()).days if c.get("exp") else None


@app.route("/")
def dash():
    cs = V.customers()
    sts = [V.status(c) for c in cs]
    s = dict(total=len(cs), active=sts.count("active"), soon=sts.count("soon"), expired=sts.count("expired"))
    need = sorted([c for c in cs if V.status(c) in ("soon", "expired")], key=lambda c: c["exp"])[:8]
    return page("dash.html", "لوحة التحكم", s=s, need=need, log=list(reversed(V.reg["log"]))[:8])


# ------------------------------------------------------------------ إصدار
def add_months(d, n):
    m = d.month - 1 + n
    y, m = d.year + m // 12, m % 12 + 1
    return date(y, m, min(d.day, monthrange(y, m)[1]))


def _expiry(f):
    mode = f.get("mode", "months")
    if mode == "never":
        return None
    if mode == "date":
        try:
            d = date.fromisoformat(f.get("date", ""))
        except ValueError:
            raise lf.LicError("تاريخ الانتهاء غير صحيح")
    else:
        try:
            d = add_months(date.today(), int(f.get("months", "12")))
        except ValueError:
            raise lf.LicError("المدة غير صحيحة")
    if d <= date.today():
        raise lf.LicError("تاريخ الانتهاء يجب أن يكون في المستقبل")
    return d


def _int(v, hi):
    try:
        return min(hi, max(0, int(v or 0)))
    except ValueError:
        return 0


@app.route("/new", methods=["GET", "POST"])
def new():
    c, mode = None, "months"
    if request.method == "POST":
        f = request.form
        mode = f.get("mode", "months")
        try:
            c = V.issue(f.get("cid") or None, f.get("customer", ""), f.get("mid", ""), _expiry(f), f.getlist("f"),
                        _int(f.get("max_emp"), 65535), _int(f.get("max_dev"), 255), f.get("phone", ""), f.get("notes", ""))
            return redirect("/customers/%s/codes" % c["id"])
        except lf.LicError as e:
            flash(str(e), "error")
            c = {"id": f.get("cid", ""), "customer": f.get("customer", ""), "mid": f.get("mid", ""), "phone": f.get("phone", ""),
                 "notes": f.get("notes", ""), "max_emp": _int(f.get("max_emp"), 65535), "max_dev": _int(f.get("max_dev"), 255),
                 "features": f.getlist("f"), "exp": f.get("date") or None}
    else:
        c = V.get(request.args.get("from", ""))
        if c:
            mode = "never" if not c.get("exp") else "date"
    sel = (c or {}).get("features") or lf.PRESETS["full"][1]
    renew = bool(c and c.get("id"))
    return page("new.html", "تجديد / تعديل ترخيص" if renew else "ترخيص جديد", c=c, renew=renew, sel=sel, mode=mode,
                dval=(c or {}).get("exp") or "")


@app.route("/customers/<cid>/codes")
def codes(cid):
    c = V.get(cid) or abort(404)
    st = V.status(c)
    return page("result.html", "تم إصدار الترخيص", c=c, st=st, stl=STL[st])


@app.route("/customers/<cid>/file")
def codefile(cid):
    c = V.get(cid) or abort(404)
    txt = ("Osama Zidan - IT & Communication Technology\r\nZK Attendance Pro - License\r\n%s\r\n\r\nCustomer : %s\r\nMachine  : %s\r\nExpiry   : %s\r\n"
           "Employees: %s   Devices: %s\r\nFeatures : %s\r\n\r\n[1] DATABASE CODE\r\n%s\r\n\r\n[2] ACTIVATION CODE\r\n%s\r\n") % (
        "-" * 50, c["customer"], c["mid"], c["exp"] or "unlimited", c["max_emp"] or "unlimited", c["max_dev"] or "unlimited",
        ", ".join(c["features"]), c["dbcode"], c["activation"])
    return Response(("\ufeff" + txt).encode("utf-8"), mimetype="text/plain",
                    headers={"Content-Disposition": 'attachment; filename="license_%s.txt"' % c["mid"].replace("-", "")})


# ------------------------------------------------------------------ العملاء
@app.route("/customers")
def customers():
    rows = []
    for c in sorted(V.customers(), key=lambda c: c["created"], reverse=True):
        st = V.status(c)
        rows.append((c, st, STL[st], _days(c)))
    return page("customers.html", "العملاء والتراخيص", rows=rows)


@app.route("/customers.csv")
def customers_csv():
    out = io.StringIO()
    w = csv.writer(out)
    w.writerow(["العميل", "رقم الجهاز", "الهاتف", "الانتهاء", "موظفون", "أجهزة", "الميزات", "الحالة", "ملاحظات"])
    for c in V.customers():
        w.writerow([c["customer"], c["mid"], c["phone"], c["exp"] or "بلا انتهاء", c["max_emp"] or "غير محدود", c["max_dev"] or "غير محدود",
                    " ".join(c["features"]), STL[V.status(c)], c["notes"]])
    return Response(("\ufeff" + out.getvalue()).encode("utf-8"), mimetype="text/csv",
                    headers={"Content-Disposition": 'attachment; filename="customers_%s.csv"' % date.today().isoformat()})


@app.route("/customers/<cid>")
def customer(cid):
    c = V.get(cid) or abort(404)
    st = V.status(c)
    return page("customer.html", c["customer"], c=c, st=st, stl=STL[st])


@app.post("/customers/<cid>/renew")
def renew(cid):
    c = V.get(cid) or abort(404)
    try:
        months = int(request.form.get("months", "12"))
        V.issue(cid, c["customer"], c["mid"], add_months(date.today(), months), c["features"], c["max_emp"], c["max_dev"], c["phone"], c["notes"])
        return redirect("/customers/%s/codes" % cid)
    except (lf.LicError, ValueError) as e:
        flash(str(e), "error")
        return redirect("/customers/" + cid)


@app.post("/customers/<cid>/info")
def info(cid):
    V.update_info(cid, request.form.get("phone", ""), request.form.get("notes", ""))
    flash("تم الحفظ", "ok")
    return redirect("/customers/" + cid)


@app.post("/customers/<cid>/archive")
def archive(cid):
    c = V.get(cid) or abort(404)
    V.set_archived(cid, not c.get("archived"))
    return redirect("/customers/" + cid)


@app.post("/customers/<cid>/delete")
def delete(cid):
    V.delete(cid)
    flash("تم حذف السجل", "ok")
    return redirect("/customers")


# ------------------------------------------------------------------ كود قاعدة البيانات
@app.route("/dbcode", methods=["GET", "POST"])
def dbcode():
    mid = code = None
    if request.method == "POST":
        try:
            mid = lf.fmt_mid(lf.mid_bytes(request.form.get("mid", "")))
            code = V.dbcode_for(mid)
        except lf.LicError as e:
            flash(str(e), "error")
    return page("dbcode.html", "كود قاعدة البيانات", mid=mid, code=code)


# ------------------------------------------------------------------ كود المالك لإدارة SQL Server (100.12.0)
@app.route("/sqlcode", methods=["GET", "POST"])
def sqlcode():
    mid = code = None
    if request.method == "POST":
        try:
            mid = lf.fmt_mid(lf.mid_bytes(request.form.get("mid", "")))
            code = "[%s]\n%s\n\n%s" % (lf.TAG_SQL, V.sqlcode_for(mid), lf.pub_key_id(V.priv.public_key()))
        except lf.LicError as e:
            flash(str(e), "error")
    return page("sqlcode.html", "كود إدارة SQL Server", mid=mid, code=code)


# ------------------------------------------------------------------ إلغاء التراخيص عن بعد (100.13.0)
RELEASES_UPLOAD = "https://github.com/osamazidanee-lab/AUREX-HR-PRO-Releases/upload/main"


@app.route("/revoked")
def revoked():
    rows = [(c, V.status(c)) for c in V.reg.get("customers", [])]
    return page("revoked.html", "إلغاء التراخيص عن بعد", rows=rows, n=len(V.reg.get("revoked", [])), upload=RELEASES_UPLOAD)


@app.post("/revoked/<cid>")
def revoke_toggle(cid):
    on = request.form.get("on") == "1"
    V.revoke(cid, on)
    flash("تم %s. نزّل ملف revoked.json وارفعه لمستودع التحديثات ليُطبّق." % ("الإلغاء" if on else "إعادة التفعيل"), "ok")
    return redirect("/revoked")


@app.route("/revoked.json")
def revoked_file():
    from flask import Response
    import json as _json
    return Response(_json.dumps(V.revoked_doc(), ensure_ascii=False, indent=1), mimetype="application/json",
                    headers={"Content-Disposition": "attachment; filename=revoked.json"})


# ------------------------------------------------------------------ الإعدادات
@app.route("/settings")
def settings():
    return page("settings.html", "الإعدادات والنسخ", pub=V.public_text(), pubfile=store.PUBFILE, datadir=store.DATA_DIR)


@app.post("/settings/password")
def set_password():
    try:
        V.change_password(request.form.get("old", ""), request.form.get("new", ""))
        flash("تم تغيير كلمة السر", "ok")
    except store.BadPassword:
        flash("كلمة السر الحالية غير صحيحة", "error")
    except ValueError as e:
        flash(str(e), "error")
    return redirect("/settings")


@app.route("/settings/backup")
def backup():
    return Response(V.export_backup(), mimetype="application/octet-stream",
                    headers={"Content-Disposition": 'attachment; filename="ZKLicenseManager_%s.zkmbackup"' % datetime.now().strftime("%Y%m%d_%H%M")})


@app.post("/settings/restore")
def restore():
    f = request.files.get("f")
    try:
        V.import_backup(f.read(), request.form.get("pw", ""))
        flash("تمت الاستعادة", "ok")
    except store.BadPassword:
        flash("كلمة سر النسخة غير صحيحة", "error")
    except Exception:
        flash("ملف النسخة غير صالح", "error")
    return redirect("/settings")


@app.errorhandler(404)
def e404(e):
    return page("error.html", "غير موجود", shell=unlocked_here(), msg="الصفحة غير موجودة"), 404
