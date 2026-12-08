"""واجهة ZK Doctor (offscreen): تُبنى النافذة وتعرض نتائج الفحص وتنفّذ إصلاحاً."""
import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
import pytest
pytest.importorskip("PySide6")
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from PySide6.QtWidgets import QApplication
from zkdesk.gui import theme
from zkdoctor import checks as C, gui


def test_doctor_window(tmp_path):
    app = QApplication.instance() or QApplication([]); theme.apply(app)
    x = C.Ctx(str(tmp_path / "app"), str(tmp_path / "bk")); x.windows = False
    x.drivers = lambda: ["ODBC Driver 18 for SQL Server"]; x.tcp = lambda h, p, t=4: None; x.free_mb = lambda p: 9999
    os.makedirs(x.app_dir); open(os.path.join(x.app_dir, "conn.json"), "w").write("{bad")
    w = gui.Main(x); res = C.run_all(x); w._show(res)
    assert len(w.res) == len(C.ALL) and w.b_all.isEnabled() and w.b_rep.isEnabled()
    cards = w.box.findChildren(gui.Card); assert len(cards) == len(C.ALL)
    chk = next(c for c in res if c.fix == "reset_config"); assert w.fix_one(chk, confirm=False)[0] and not os.path.exists(os.path.join(x.app_dir, "conn.json"))
    w.ring.set(40); w.ring.shown = 40; w.ring.grab(); w.grab()
