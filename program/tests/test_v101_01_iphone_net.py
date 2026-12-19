"""101.0.1: بورت تطبيق الآيفون في قواعد جدار ويندوز والمايكروتك، وحذف التحويل القديم، وفحص الاتصال."""
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from zkdesk import iphone, netlink, shield as SH  # noqa: E402
from tests.test_v100410_attr import mk  # noqa: E402


def _iph(r, on=True, ext=7418, port=8790):
    r.set_setting("iphone_enabled", "1" if on else "0")
    r.set_setting("iphone_ext_port", str(ext)); r.set_setting("iphone_port", str(port))
    r.set_setting("iphone_domain", "alnoor-hr")
    return r


class Runner:
    def __init__(self, shown=()):
        self.cmds = []; self.shown = set(shown)

    def __call__(self, cmd):
        self.cmds.append(cmd)
        if "show" in cmd:
            name = next(c for c in cmd if c.startswith("name=")).split("=", 1)[1]
            return (0, "Rule Name: %s" % name) if name in self.shown else (1, "No rules match")
        return 0, "Ok."


def test_windows_rule_opens_iphone_port_only_when_enabled():
    r = _iph(mk())
    run = Runner()
    res = SH.win_apply(r, 8787, runner=run)
    adds = [c for c in run.cmds if "add" in c and "name=AUREX iPhone" in c]
    assert adds and "localport=8790" in adds[0] and "action=allow" in adds[0]
    assert any(x[0] == "خادم تطبيق الآيفون" and x[1] for x in res)
    r.set_setting("iphone_enabled", "0")
    run2 = Runner(); SH.win_apply(r, 8787, runner=run2)
    assert not [c for c in run2.cmds if "add" in c and "name=AUREX iPhone" in c]
    assert [c for c in run2.cmds if "delete" in c and "name=AUREX iPhone" in c]


def test_mikrotik_rules_forward_and_allow_iphone_before_final_drop():
    rules = SH.mt_rules("192.168.88.0/24", "192.168.88.10", 8787, 48787, iphone=(8790, 7418))
    nat = [f for p, f, _ in rules if p == "ip/firewall/nat"]
    assert any(f["chain"] == "dstnat" and f["dst-port"] == "7418" and f["to-ports"] == "8790" for f in nat)
    assert any(f["chain"] == "srcnat" and f["dst-port"] == "8790" for f in nat)
    flt = [f for p, f, _ in rules if p == "ip/firewall/filter"]
    acc = next(i for i, f in enumerate(flt) if f.get("comment") == "AUREX: iPhone")
    drop = next(i for i, f in enumerate(flt) if f.get("comment") == "AUREX: nothing else to server")
    assert acc < drop and flt[acc]["dst-port"] == "8790" and flt[acc]["action"] == "accept"
    script = SH.mt_script("192.168.88.0/24", "192.168.88.10", 8787, 48787, iphone=(8790, 7418))
    assert "dst-port=7418" in script and "to-ports=8790" in script
    assert "7418" not in SH.mt_script("192.168.88.0/24", "192.168.88.10", 8787, 48787)


class FakeMT:
    def __init__(self, nat):
        self.nat = nat

    def _req(self, method, path, body=None):
        return self.nat if path == "ip/firewall/nat" else []


def test_heal_detects_missing_iphone_forward():
    r = _iph(mk()); r.set_setting("mobile_port", "8787"); r.set_setting("ext_port", "48787")
    android = [{"chain": "dstnat", "dst-port": "48787", "to-ports": "8787", "comment": "AUREX-NAT"},
               {"chain": "srcnat", "dst-port": "8787", "comment": "AUREX-hairpin"}]
    assert netlink.mt_nat_ok(r, FakeMT(android)) == (False, False)
    assert netlink.mt_iphone_ok(r, FakeMT(android)) is False
    full = android + [{"chain": "dstnat", "dst-port": "7418", "to-ports": "8790", "comment": "AUREX-NAT-iPhone"},
                      {"chain": "srcnat", "dst-port": "8790", "comment": "AUREX-hairpin-iPhone"}]
    assert netlink.mt_nat_ok(r, FakeMT(full)) == (True, True)
    assert netlink.mt_iphone_ok(r, FakeMT(full)) is True
    r.set_setting("iphone_enabled", "0")
    assert netlink.mt_nat_ok(r, FakeMT(android)) == (True, True)


def test_router_open_uses_mikrotik_when_connected():
    r = _iph(mk()); r.set_setting("shield_mt", "1"); r.set_setting("mt_host", "192.168.88.1")
    ok, msg = iphone.router_open(r, {"mt_apply": lambda repo: [("x", True, "")]})
    assert ok and "المايكروتك" in msg and "7418" in msg
    ok, msg = iphone.router_open(r, {"mt_apply": lambda repo: [("x", False, "denied")]})
    assert not ok and "denied" in msg


def test_router_open_removes_old_upnp_port_after_change():
    r = _iph(mk(), ext=443)
    adds, dels = [], []
    ops = {"discover": lambda: "http://192.168.1.1/d.xml", "control_url": lambda d: ("http://192.168.1.1/c", "st"),
           "add": lambda *a: adds.append(a), "delete": lambda *a: dels.append(a)}
    assert iphone.router_open(r, ops)[0] and not dels
    r.set_setting("iphone_ext_port", "7418")
    assert iphone.router_open(r, ops)[0]
    assert dels and dels[0][2] == 443 and adds[-1][2] == 7418
    assert json.loads(r.setting("iphone_upnp"))["port"] == 7418


def _diag(r, **ops):
    base = {"connect": lambda h, p: None, "public_ip": lambda: "85.112.40.17", "resolve": lambda d: "85.112.40.17",
            "reach": lambda a: (True, 20), "router_ip": lambda u, st: "85.112.40.17",
            "runner": Runner(shown={"AUREX iPhone"})}            # جدار ويندوز وهمي: لا يقرأ جدار جهاز الاختبار الحقيقي
    base.update(ops)
    return iphone.diagnose(r, False, base)


def test_diagnose_flags_cgnat_and_wrong_dns():
    r = _iph(mk())
    r.set_setting("iphone_upnp", json.dumps({"url": "http://192.168.1.1/c", "st": "st", "port": 7418, "lan": "192.168.1.10"}))
    rows = _diag(r)
    assert not [x for x in rows if x[0] == "bad" and "شهادة" not in x[1]]
    rows = _diag(r, router_ip=lambda u, st: "100.70.3.9")
    assert any(x[0] == "bad" and "100.70.3.9" in x[1] for x in rows)
    rows = _diag(r, resolve=lambda d: "1.2.3.4")
    assert any(x[0] == "bad" and "1.2.3.4" in x[2] for x in rows)


def test_diagnose_reports_server_not_listening_and_unforwarded_port():
    r = _iph(mk())

    def refuse(h, p):
        raise OSError("refused")
    rows = _diag(r, connect=refuse)
    assert any(x[0] == "bad" and "8790" in x[1] for x in rows)
    rows = _diag(r, runner=Runner())                                  # قاعدة ويندوز غير موجودة
    assert any(x[0] == "bad" and "جدار حماية ويندوز" in x[1] for x in rows)
    assert any(x[0] == "warn" and "7418" in x[1] for x in rows)


def test_iphone_page_has_check_button(monkeypatch):
    from zkdesk import extaccess
    monkeypatch.setattr(extaccess, "public_ip", lambda *a, **k: "85.112.40.17")
    monkeypatch.setattr(extaccess, "test_reach", lambda *a, **k: (False, None))
    monkeypatch.setattr(iphone.socket if hasattr(iphone, "socket") else __import__("socket"), "gethostbyname", lambda d: "85.112.40.17")
    from PySide6.QtWidgets import QApplication
    app = QApplication.instance() or QApplication([])
    from zkdesk.gui import pages
    pages.SYNC = True
    from zkdesk.gui.iphone_page import IPhonePage
    r = _iph(mk(), on=False)
    p = IPhonePage(r, None)
    assert p.b_diag.isEnabled()
    p.diagnose()
    txt = p.log.toPlainText()
    assert "النتيجة" in txt and "تطبيق الآيفون مفعّل" in txt
    assert app
