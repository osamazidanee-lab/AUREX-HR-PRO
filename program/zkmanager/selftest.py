"""فحص ذاتي لمدير التراخيص المبني (يُشغَّل من build_manager.bat): يستعمل مجلد بيانات مؤقتاً ولا يلمس بياناتك."""
import os, re, tempfile, traceback


def run(path):
    out = []
    try:
        os.environ["ZKM_DATA_DIR"] = tempfile.mkdtemp(prefix="zkm_selftest_")
        from datetime import date, timedelta
        from zkapp import licformat as lf
        from zkmanager import store
        from zkmanager.app import app
        c = app.test_client()
        tok = lambda h: re.search(r'name="csrf" content="(\w+)"', h).group(1)
        h = c.get("/setup", follow_redirects=True).get_data(as_text=True)
        assert "الإعداد الأول" in h
        r = c.post("/setup", data={"_csrf": tok(h), "pw": "Owner-Pass-12345", "pw2": "Owner-Pass-12345"})
        assert r.status_code == 302
        h = c.get("/new").get_data(as_text=True)
        r = c.post("/new", data={"_csrf": tok(h), "customer": "Selftest Co", "mid": "AAAA-BBBB-CCCC", "mode": "months", "months": "6",
                                 "f": ["hr", "payroll"], "max_emp": "5", "max_dev": "1"})
        assert r.status_code == 302, r.status_code
        page = c.get(r.headers["Location"]).get_data(as_text=True)
        assert "كود التفعيل" in page
        pub = lf.pub_from_text(open(store.PUBFILE).read())
        rec = store.Vault  # noqa
        from zkmanager.app import V
        cust = V.customers()[0]
        info = lf.parse_activation(cust["activation"], pub, "AAAA-BBBB-CCCC")
        assert info["features"] == {"hr", "payroll"} and info["max_emp"] == 5 and info["max_dev"] == 1
        lf.verify_dbcode(cust["dbcode"], pub, "AAAA-BBBB-CCCC")
        out.append("manager_license_ok=1")
        out.append("SELFTEST_OK")
    except Exception:
        out.append("SELFTEST_FAIL\n" + traceback.format_exc())
    open(path, "w", encoding="utf-8").write("\n".join(out))
