"""لقطات حقيقية لبرنامج 3.1 (Flask + Chromium): python tools/shots_web.py OUTDIR  (يُشغَّل من مجلد program)"""
import os, sys, tempfile, threading
from datetime import datetime
root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
out = os.path.abspath(sys.argv[1]); os.makedirs(out, exist_ok=True)
os.chdir(os.path.join(root, "program")); sys.path[:0] = [os.getcwd(), os.path.join(root, "manager")]
tmp = tempfile.mkdtemp(); os.environ["ZK_DATA_DIR"] = tmp + "/a"; os.environ["ZKM_DATA_DIR"] = tmp + "/m"
from zkmanager import store
V = store.Vault(); V.create("QA-owner-pass-123")
from zkapp import license_pub, licformat as lf
license_pub.PUBLIC_KEY = V.public_text()
from zkapp import db, license as lic, web
web.setup(); mid = lic.machine_id()
from werkzeug.serving import make_server
srv = make_server("127.0.0.1", 5077, web.app, threaded=True); threading.Thread(target=srv.serve_forever, daemon=True).start()
B = "http://127.0.0.1:5077"
from playwright.sync_api import sync_playwright
with sync_playwright() as p:
    br = p.chromium.launch(); pg = br.new_page(viewport={"width": 1280, "height": 800}, device_scale_factor=1)
    def shot(path, name, full=True):
        pg.goto(B + path); pg.wait_for_timeout(400); pg.screenshot(path=os.path.join(out, name + ".png"), full_page=full); print("saved", name, pg.url)
    shot("/", "01_start")                      # يتحول لصفحة كود قاعدة البيانات
    ok, _, key = lic.verify_dbcode(V.dbcode_for(mid)); db.open_db(key)
    pg.goto(B + "/"); pg.wait_for_timeout(300)
    shot("/", "02_after_db")                   # صفحة التفعيل/الإنشاء
    lic.activate(V.issue(None, "شركة النور", mid, None, lf.FKEYS, 0, 0)["activation"])
    pg.goto(B + "/setup"); pg.wait_for_timeout(300)
    if pg.locator("input[name=u]").count():
        pg.fill("input[name=fn]", "أسامة زيدان"); pg.fill("input[name=u]", "admin"); pg.fill("input[name=p]", "Str0ng-Passw0rd!x"); pg.fill("input[name=p2]", "Str0ng-Passw0rd!x"); pg.screenshot(path=os.path.join(out, "03_setup.png")); pg.press("input[name=p2]", "Enter"); pg.wait_for_timeout(800)
    pg.goto(B + "/login"); pg.wait_for_timeout(300)
    if pg.locator("input[name=u]").count():
        pg.fill("input[name=u]", "admin"); pg.fill("input[name=p]", "Str0ng-Passw0rd!x"); pg.press("input[name=p]", "Enter"); pg.wait_for_timeout(800)
    db.x("INSERT INTO employees(code,name_ar,name_en,hourly_rate,salary_type) VALUES('7','أحمد خالد','Ahmad',25,'hourly')")
    db.insert_punches([(1, "7", datetime.now().replace(hour=h_, minute=1, second=0).strftime("%Y-%m-%d %H:%M:%S"), 1, 0, "sync") for h_ in (8, 16)])
    for i, (path, nm) in enumerate((("/", "04_home"), ("/employees", "05_employees"), ("/devices", "06_devices"), ("/report", "07_report"), ("/payroll", "08_payroll"), ("/g/hr", "09_hr"), ("/license", "10_license"), ("/request", "11_request")), 0):
        try: shot(path, nm)
        except Exception as e: print("skip", path, e)
    br.close()
