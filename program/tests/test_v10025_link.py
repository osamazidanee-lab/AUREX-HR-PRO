"""100.25.0: شاشة ربط جوال المدير الموسّعة (البورتات، المايكروتك والتحديث التلقائي، الفحص الشامل)،
وجوالات الموظفين من داخل الشركة فقط + استثناء أجهزة، والموقع GPS بقرار مدير النظام."""
import os, sys, json
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from datetime import datetime
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdesk import mobile, netlink, schema, shield as SH
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo

PUB = "185.220.101.47"
LAN = "192.168.10.44"


def mk():
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32))); r.add_shift("ص")
    r.set_setting("mobile_enabled", "1"); r.set_setting("shield_win", "0")
    return r


class FakeMT:
    """مايكروتك وهمي: يحفظ قواعد NAT ليُختبر الإصلاح الذاتي."""
    def __init__(self):
        self.nat, self.calls, self.n = [], [], 0

    def http(self, method, url, body):
        self.calls.append((method, url, body))
        if url.endswith("system/resource"):
            return {"version": "7.16", "board-name": "hEX"}
        path = url.split("/rest/", 1)[1]
        if path == "ip/firewall/nat":
            if method == "GET":
                return list(self.nat)
            if method == "PUT":
                self.n += 1; self.nat.append(dict(body, **{".id": "*%d" % self.n})); return {}
        if path.startswith("ip/firewall/nat/") and method == "DELETE":
            self.nat = [x for x in self.nat if x[".id"] != path.rsplit("/", 1)[1]]; return {}
        return [] if method == "GET" else {}

    def factory(self, repo):
        return SH.MikroTik("192.168.10.1", "aurex-api", "pw", http=self.http)


def runner_log():
    cmds = []
    def run(cmd):
        cmds.append(cmd); return 0, " ".join(cmd)
    return cmds, run


# ------------------------------------------------------------------ البورتات
def test_set_ports_moves_everything():
    r = mk(); r.set_setting("mt_host", "192.168.10.1"); r.set_setting("shield_mt", "1")
    r.set_setting("ext_on", "1"); r.set_setting("ext_mode", "manual"); r.set_setting("mobile_external", "213.6.209.122:48787")
    mt = FakeMT(); cmds, run = runner_log(); restarted = []
    out = netlink.set_ports(r, 9443, 55449, runner=run, mt_factory=mt.factory, restart=lambda: restarted.append(1) or "")
    assert r.num_setting("mobile_port", 0) == 9443 and netlink.ext_port(r) == 55449
    assert r.setting("mobile_external") == "213.6.209.122:55449"                                   # العنوان الخارجي يتبع البورت
    assert any("localport=9443" in c for cmd in cmds for c in cmd if "AUREX Mobile" in " ".join(cmd))  # جدار ويندوز على البورت الجديد
    nat = [x for x in mt.nat if x.get("chain") == "dstnat"][0]; assert nat["dst-port"] == "55449" and nat["to-ports"] == "9443"
    assert restarted and all(ok is not False for _, ok, _ in out)
    assert "تغيير البورتات" in netlink.log_rows(r)[0]["text"]
    with pytest.raises(ValueError):
        netlink.set_ports(r, 80, 55449)


# ------------------------------------------------------------------ التحديث التلقائي
def test_watch_updates_ip_and_heals_mikrotik():
    r = mk(); r.set_setting("mt_host", "192.168.10.1"); r.set_setting("shield_mt", "1"); r.set_setting("ext_port", 55449)
    r.set_setting("ext_on", "1"); r.set_setting("ext_mode", "manual"); r.set_setting("mobile_external", "213.6.200.17:55449"); r.set_setting("nl_last_ip", "213.6.200.17")
    mt = FakeMT(); notes = []
    out = netlink.watch(r, public=lambda: "213.6.209.122", mt_factory=mt.factory, notify=lambda t, x: notes.append(x))
    assert out["ip_changed"] == ("213.6.200.17", "213.6.209.122") and r.setting("mobile_external") == "213.6.209.122:55449"
    assert out["healed"] and any(x.get("chain") == "dstnat" for x in mt.nat)                 # القاعدة كانت ناقصة ← أُعيدت
    assert len(notes) == 2
    mt.nat = [x for x in mt.nat if x.get("chain") != "srcnat"]                                # حذف الـ hairpin يدوياً
    out = netlink.watch(r, public=lambda: "213.6.209.122", mt_factory=mt.factory)
    assert "ip_changed" not in out and out["healed"] and any(x.get("chain") == "srcnat" for x in mt.nat)
    out = netlink.watch(r, public=lambda: "213.6.209.122", mt_factory=mt.factory)
    assert not out["healed"] and not out["failed"]                                             # كل شيء سليم
    r.set_setting("nl_ipwatch", "0"); out = netlink.watch(r, public=lambda: "1.1.1.1", mt_factory=mt.factory)
    assert "ip_changed" not in out


def test_watch_ddns_keeps_name_and_reports_mt_login_failure_once():
    r = mk(); r.set_setting("ext_on", "1"); r.set_setting("ext_mode", "manual"); r.set_setting("ext_ddns", "acme.duckdns.org")
    r.set_setting("mobile_external", "acme.duckdns.org:55449"); r.set_setting("nl_last_ip", "1.1.1.1")
    r.set_setting("mt_host", "192.168.10.1"); r.set_setting("shield_mt", "1")
    def bad(repo):
        raise ValueError("401 Unauthorized")
    netlink.watch(r, public=lambda: "2.2.2.2", mt_factory=bad)
    assert r.setting("mobile_external") == "acme.duckdns.org:55449"
    netlink.watch(r, public=lambda: "2.2.2.2", mt_factory=bad)
    assert sum(1 for x in netlink.log_rows(r) if ("فشل الدخول" in x["text"] or "تعذّر الدخول" in x["text"])) == 1


# ------------------------------------------------------------------ الفحص الشامل
def test_full_check_and_fix():
    r = mk(); r.set_setting("mt_host", "192.168.10.1"); r.set_setting("shield_mt", "1"); r.set_setting("ext_on", "1"); r.set_setting("mobile_external", "213.6.209.122:55449")
    mt = FakeMT(); cmds, run = runner_log()

    class S:
        httpd = object()
    rows = netlink.check(r, S(), runner=run, mt_factory=mt.factory, reach=lambda a: (True, 38), admin=True)
    k = {x["k"]: x for x in rows}
    assert [x["k"] for x in rows] == ["admin", "server", "win", "mt", "nat", "hairpin", "net"]
    assert k["admin"]["ok"] and k["server"]["ok"] and k["mt"]["ok"] and k["net"]["ok"]
    assert k["nat"]["ok"] is False and "إصلاح" in k["nat"]["fix"]
    netlink.fix_all(r, runner=run, mt_factory=mt.factory)
    k = {x["k"]: x for x in netlink.check(r, S(), runner=run, mt_factory=mt.factory, reach=lambda a: (True, 38), admin=False)}
    assert k["nat"]["ok"] and k["hairpin"]["ok"] and k["admin"]["ok"] is False and "مسؤول" in k["admin"]["fix"]


# ------------------------------------------------------------------ داخل الشركة فقط
def test_employee_pairing_lan_only_and_exceptions():
    r = mk(); eid = r.add_employee(code="5", name_ar="يوسف", hourly_rate=10, salary_type="hourly"); r.set_setting("pair_vcode_lan", "0")
    st = mobile.State(r); tok, v = st.emp_qr_new(eid)
    with pytest.raises(mobile.ApiError) as e:
        st.emp_pair_qr(tok, "Pixel", mobile.CERT_APP_SHA256, PUB, v)
    assert e.value.status == 403 and "داخل الشركة" in str(e.value)
    assert not st.shield.is_banned(PUB) and any(x["kind"] == "policy" for x in st.shield.log_rows())
    out = st.emp_pair_qr(tok, "Pixel", mobile.CERT_APP_SHA256, LAN, "")
    did = out["emp_device_id"]; d = st.emp_devices()[did]
    assert mobile.device_policy_block(r, d, LAN) == ""
    assert "داخل الشركة فقط" in mobile.device_policy_block(r, d, PUB)                      # البصمة من الخارج مرفوضة
    netlink.set_ext_exception(st, did, True, "2026-12-31"); d = st.emp_devices()[did]
    assert mobile.device_policy_block(r, d, PUB, now=datetime(2026, 12, 20, 10)) == ""        # مستثنى
    assert "انتهى السماح" in mobile.device_policy_block(r, d, PUB, now=datetime(2027, 1, 2, 10))
    assert [x for x, _ in netlink.ext_exceptions(st)] == [did]
    netlink.set_ext_exception(st, did, False); assert "داخل الشركة" in mobile.device_policy_block(r, st.emp_devices()[did], PUB)
    r.set_setting("emp_net", "all"); assert mobile.device_policy_block(r, st.emp_devices()[did], PUB) == ""


def test_employee_qr_carries_lan_only():
    r = mk(); r.set_setting("mobile_external", "213.6.209.122:55449"); srv = mobile.Server(r, 8787); srv.fingerprint = "f" * 64
    d = json.loads(srv.qr_payload_emp("tok", "auto")); assert d["h"] == mobile.lan_ip() and "x" not in d
    m = json.loads(srv.qr_payload("12345678", "auto")); assert m["h"] == mobile.lan_ip() and m["x"] == "213.6.209.122:55449"   # المدير: الداخلي أولاً


# ------------------------------------------------------------------ GPS
def test_gps_modes_exempt_and_fake():
    r = mk(); eid = r.add_employee(code="7", name_ar="سارة", hourly_rate=10, salary_type="hourly"); e = r.employee(eid)
    assert mobile.do_checkin(r, eid, {})["ok"]                                                 # معطّل: بلا موقع
    assert mobile.emp_day(r, e)["gps"] == "off"
    r.set_setting("geo_mode", "block"); r.set_setting("geo_lat", "31.504120"); r.set_setting("geo_lon", "34.466580"); r.set_setting("geo_radius", 150)
    assert mobile.emp_day(r, e)["gps"] == "block"
    with pytest.raises(mobile.ApiError) as ex:
        mobile.do_checkin(r, eid, {"g": [31.515, 34.466]})
    assert ex.value.status == 403 and "خارج نطاق الشركة" in str(ex.value)
    with pytest.raises(mobile.ApiError) as ex:
        mobile.do_checkin(r, eid, {"g": [31.50415, 34.46660], "mk": 1})
    assert "وهمي" in str(ex.value)
    r.db.x("DELETE FROM punches"); assert mobile.do_checkin(r, eid, {"g": [31.50415, 34.46660]})["ok"]
    r.set_setting("geo_exempt", json.dumps([eid])); assert mobile.emp_day(r, e)["gps"] == "off"
    r.db.x("DELETE FROM punches")
    assert mobile.do_checkin(r, eid, {"g": [40.0, 30.0], "mk": 1})["ok"]                         # مستثنى: لا فحص
    r.set_setting("geo_exempt", "[]"); r.set_setting("geo_mode", "warn")
    assert netlink.gps_mode_for(r, e) == "warn"


# ------------------------------------------------------------------ الواجهة
def test_link_pages_have_new_tabs(tmp_path):
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import shield_pages, sys_pages, guard_pages
    assert not hasattr(sys_pages, "MobilePage") and not hasattr(guard_pages, "ExtAccessPage")
    r = mk(); r.add_employee(code="9", name_ar="أحمد", hourly_rate=10, salary_type="hourly")
    m = shield_pages.MgrLinkPage(r, None, None); m.refresh()
    assert len(m.tabbtn) == 2 and m.stack.count() == 2 and m.p_int.value() == 8787 and m.cmode["lan"].isChecked()
    m.go(1); assert m.stack.currentIndex() == 1
    e = shield_pages.EmpLinkPage(r, None, None); e.refresh()
    assert len(e.tabbtn) == 2 and e.net_lan.isChecked() and e.gps["off"].isChecked() and e._mode() == "lan"
    s = shield_pages.ShieldPage(r, None, None); s.refresh()
    assert not hasattr(s, "one_click") and not hasattr(s, "mt_host")


# ------------------------------------------------------------------ 100.25.1: تحويل يدوي
def test_manual_forward_and_external_port_in_qr():
    r = mk(); r.set_setting("mobile_external", "213.6.209.122"); r.set_setting("ext_port", 55449); r.set_setting("mobile_port", 34358)
    srv = mobile.Server(r, 34358); srv.fingerprint = "f" * 64
    d = json.loads(srv.qr_payload("12345678", "auto")); assert d["x"] == "213.6.209.122:55449" and d["p"] == 34358   # عنوان قديم بلا بورت
    cmds, run = runner_log()
    out = netlink.manual_forward(r, runner=run, public=lambda: "213.6.209.122")
    assert out[0][1] and r.setting("mobile_external") == "213.6.209.122:55449" and r.setting("ext_on") == "1" and r.setting("ext_mode") == "manual"
    netlink.set_ports(r, 34358, 55450, runner=run)
    assert r.setting("mobile_external") == "213.6.209.122:55450"
    r2 = mk(); r2.set_setting("mobile_external", "213.6.209.122:48787")                 # الوصول الخارجي غير مفعّل: العنوان يتبع البورت أيضاً
    netlink.set_ports(r2, 34358, 55449, runner=run); assert r2.setting("mobile_external") == "213.6.209.122:55449"
