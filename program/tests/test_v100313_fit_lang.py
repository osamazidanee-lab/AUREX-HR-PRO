"""100.31.3 — صيانة التصميم الملكي: كل نصوص الرئيسية والدخول الجديدة مترجمة للإنجليزي، الرئيسية لا تتجاوز مقاس الشاشة
(1366×768 وما فوق)، النص الطويل يُختصر بـ«…» بدل القص، وبطاقات «المداومون الآن» لا يتداخل فيها الاسم مع الصورة بالإنجليزي."""
import ast
import os
import re
from datetime import datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QLabel, QScrollArea

app = QApplication.instance() or QApplication([])

from zkdesk import i18n  # noqa: E402
from zkdesk.gui import homecards  # noqa: E402

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AR = re.compile(r"[؀-ۿ]")


def _t_literals(path):
    tree = ast.parse(open(path, encoding="utf-8").read())
    for n in ast.walk(tree):
        if isinstance(n, ast.Call) and getattr(n.func, "id", None) == "T" and n.args and isinstance(n.args[0], ast.Constant) and isinstance(n.args[0].value, str):
            yield n.args[0].value


def test_new_screens_have_english():
    missing = []
    for rel in ("zkdesk/gui/homecards.py", "zkdesk/gui/loginfx.py", "zkdesk/homefeed.py"):
        for s in _t_literals(os.path.join(HERE, rel)):
            if AR.search(s) and AR.search(i18n.T(s, "en")):
                missing.append((rel, s))
    assert not missing, missing[:10]


def _feed():
    now = datetime.now()
    base = {"code": "1", "dept": "Sales", "dept_id": 1, "first": now - timedelta(hours=2), "last": None, "open_from": now - timedelta(hours=2), "closed_sec": 0.0,
            "today_sec": 0.0, "late": 0, "day_req": 8, "day_pct": 25.0, "day_done": False, "month_hours": 50.0, "limit": 160.0, "month_pct": 30.0,
            "month_over": False, "over_hours": 0.0, "over_cost": 0.0, "forgot": False, "month_warn": False, "under": 0, "hours": 1.0, "req_sofar": 0}
    items = [dict(base, id=k, name="Employee %d" % k, state="in") for k in range(30)]
    feed = {"week": [], "security": {"attempts": 0, "banned": 0, "phones": 0}, "devices": {"devices": [{"name": "Gate", "ip": "192.168.1.201", "online": True, "ms": 4, "today": 12}], "interval": 10, "next": ""},
            "phones": {"list": [], "inside": 0, "outside": 0, "mgr": 0, "attempts": 0, "banned": 0}, "backup": [], "docs": []}
    return feed, items


def _body(lang, w, h):
    i18n._LANG[:] = [i18n._PATH, lang, 1e18]
    sc = QScrollArea(); sc.setWidgetResizable(True); sc.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
    hb = homecards.HomeBody2(); hb.setLayoutDirection(Qt.RightToLeft if lang == "ar" else Qt.LeftToRight)
    sc.setWidget(hb); feed, items = _feed(); hb.fill_all(feed, items, [])
    sc.resize(w, h); sc.show(); app.processEvents(); hb.fit(sc.viewport().height()); app.processEvents(); getattr(hb, "_shrink", lambda: None)(); app.processEvents()
    return sc, hb


def test_home_fits_small_screens_without_clipping():
    try:
        for lang in ("ar", "en"):
            for w, h in ((1220, 570), (1306, 600), (1306, 630)):
                sc, hb = _body(lang, w, h)
                assert hb.height() <= sc.viewport().height() + 1, (lang, w, h, hb.height(), sc.viewport().height())
                sc.hide(); sc.deleteLater(); app.processEvents()
    finally:
        i18n._LANG[:] = [None, None, 0.0]


def test_long_text_elides_instead_of_cutting():
    lb = homecards.ElideLabel("Documents and contracts expiring soon"); lb.show(); lb.resize(80, 20); app.processEvents()
    assert lb.text() == "Documents and contracts expiring soon"          # النص الأصلي باقٍ
    assert lb.toolTip() == lb.text()                                      # والكامل بالتلميح
    assert lb.sizeHint().width() > 150 and lb.minimumSizeHint().width() <= 24
    lb.resize(600, 20); app.processEvents(); assert lb.toolTip() == ""
    b = homecards.ElideButton("Pull now from all devices"); b.show(); b.resize(70, 30); app.processEvents()
    assert "…" in b.text() and b.text_full() == "Pull now from all devices"
    assert b.sizeHint().width() > 150
    lb.hide(); b.hide()
    b.show(); b.resize(400, 30); app.processEvents(); assert b.text() == "Pull now from all devices"


def test_home_text_never_cut_mid_word():
    """أي نص سطر واحد بالرئيسية (عدا لوحة المداومين المرسومة) إما يتسع كاملاً أو يُختصر بـ«…» مع النص الكامل بالتلميح (عرض الخط يختلف بين الأجهزة)."""
    try:
        for lang, w, h in (("en", 1860, 880), ("en", 1306, 630), ("ar", 1306, 630)):
            sc, hb = _body(lang, w, h)
            bad = []
            for lb in hb.findChildren(QLabel):
                if not lb.isVisibleTo(hb) or not lb.text() or lb.wordWrap() or "<" in lb.text() or lb.width() <= 0:
                    continue
                if lb.fontMetrics().horizontalAdvance(lb.text()) > lb.width() + 2:
                    if not isinstance(lb, homecards.ElideLabel) or lb.toolTip() != lb.text():
                        bad.append(lb.text())
            assert not bad, (lang, w, bad)
            sc.hide(); sc.deleteLater(); app.processEvents()
    finally:
        i18n._LANG[:] = [None, None, 0.0]


def test_pager_prev_comes_first():
    i18n._LANG[:] = [i18n._PATH, "en", 1e18]
    try:
        hb = homecards.HomeBody2(); d = hb.duty; lay = d.b_prev.parentWidget().layout()
        found = []
        def walk(l):
            for i in range(l.count()):
                it = l.itemAt(i)
                if it.widget() in (d.b_prev, d.b_pause, d.b_next):
                    found.append(it.widget())
                elif it.layout() is not None:
                    walk(it.layout())
        walk(lay)
        assert found == [d.b_prev, d.b_pause, d.b_next]
    finally:
        i18n._LANG[:] = [None, None, 0.0]
