import base64, os, socket, sys, threading, time, traceback, urllib.request, webbrowser
from .config import DATA_DIR, PORT


def log_error(text):
    try:
        with open(os.path.join(DATA_DIR, "crash.log"), "a", encoding="utf-8") as f:
            f.write("[%s]\n%s\n\n" % (time.strftime("%Y-%m-%d %H:%M:%S"), text))
    except Exception:
        pass


def message(text):
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(0, text, "ZK Attendance Pro", 0x10)
    except Exception:
        pass


def port_free(p):
    s = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
    try:
        s.bind(("127.0.0.1", p))
        return True
    except OSError:
        return False
    finally:
        s.close()


def is_ours(p):
    try:
        return urllib.request.urlopen("http://127.0.0.1:%d/login" % p, timeout=3).headers.get("X-App") == "ZKAttendancePro"
    except Exception as e:
        return getattr(e, "headers", None) is not None and e.headers.get("X-App") == "ZKAttendancePro"


def auto_unlock(web):
    """إن كان الكود محفوظاً (DPAPI) وقاعدة البيانات موجودة: افتحها بصمت."""
    from . import db, license as lic, vault
    sig = vault.recall()
    if not sig or not db.exists():
        return
    ok, _, key = lic.verify_dbcode(base64.b32encode(sig).decode())
    if ok:
        try:
            web.attach(key)
        except db.BadKey:
            pass


def run():
    port = PORT
    if not port_free(port):
        if is_ours(port):
            webbrowser.open("http://127.0.0.1:%d" % port)
            return
        for p in range(PORT + 1, PORT + 20):
            if port_free(p):
                port = p
                break
        else:
            raise RuntimeError("لا يوجد منفذ حر")
    from . import web
    from waitress import serve
    web.setup()
    auto_unlock(web)
    threading.Thread(target=lambda: (time.sleep(1.5), webbrowser.open("http://127.0.0.1:%d" % port)), daemon=True).start()
    serve(web.app, host="127.0.0.1", port=port, threads=8, ident="")


def selftest(path):
    """فحص ذاتي للنسخة المبنية: تشفير القاعدة، Excel، PDF العربي، التوقيعات، النسخ الاحتياطي."""
    out = []
    try:
        from datetime import datetime
        from . import db, exports, license as lic, payroll, web, backup
        web.setup()
        key = os.urandom(32)
        db.open_db(key)
        db.x("INSERT OR IGNORE INTO employees(code,name_ar,hourly_rate) VALUES('1','أحمد علي',20)")
        for h in (8, 16):
            db.insert_punches([(1, "1", datetime.now().replace(hour=h, minute=3, second=0).strftime("%Y-%m-%d %H:%M:%S"), 1, 0, "sync")])
        month = datetime.now().strftime("%Y-%m")
        p = payroll.payroll(month, live=True)[0][0]
        out.append("pdf_employee=%d" % len(exports.employee_pdf(p["emp"], month, p["days"], p["t"])))
        out.append("pdf_payslip=%d" % len(exports.payslip_pdf(p, month)))
        out.append("xlsx_payroll=%d" % len(exports.payroll_xlsx(month, [p])))
        out.append("license_bad_key=%s" % (lic.verify("AAAA")[0],))
        from datetime import date, timedelta
        from cryptography.hazmat.primitives import serialization
        from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey
        from . import license_pub, licformat as lf
        pk = Ed25519PrivateKey.generate()
        old = license_pub.PUBLIC_KEY
        license_pub.PUBLIC_KEY = lf.b32(pk.public_key().public_bytes(serialization.Encoding.Raw, serialization.PublicFormat.Raw))
        mid = lic.machine_id()
        okc, _, inf = lic.parse(lf.make_activation(pk, mid, date.today() + timedelta(days=5), ["hr", "payroll"], 7, 2, "Selftest"))
        assert okc and inf["max_emp"] == 7 and inf["features"] == {"hr", "payroll"}
        assert not lic.parse(lf.make_activation(pk, "AAAA-BBBB-CCCC", None, ["hr"]))[0]
        assert lic.verify_dbcode(lf.make_dbcode(pk, mid))[0]
        license_pub.PUBLIC_KEY = old
        out.append("license_roundtrip=ok")
        blob = backup.make_encrypted("password123")
        backup.restore_encrypted(blob, "password123")
        db.flush(force=True)
        raw = open(db.DB_PATH, "rb").read()
        assert raw.startswith(db.MAGIC) and b"SQLite format" not in raw[:64]
        out.append("db_encrypted=ok")
        out.append("SELFTEST_OK")
    except Exception:
        out.append("SELFTEST_FAIL\n" + traceback.format_exc())
    open(path, "w", encoding="utf-8").write("\n".join(out))


def main():
    if "--selftest" in sys.argv:
        selftest(sys.argv[sys.argv.index("--selftest") + 1])
        return
    try:
        run()
    except Exception:
        err = traceback.format_exc()
        log_error(err)
        message("تعذّر تشغيل البرنامج.\n\nالتفاصيل محفوظة في:\n%s\n\n%s" % (os.path.join(DATA_DIR, "crash.log"), err[-500:]))
        sys.exit(1)
