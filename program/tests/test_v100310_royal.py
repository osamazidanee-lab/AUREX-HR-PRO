"""100.31.0 — الدائرة الملكية (ليلي/نهاري، التفعيل أفخم)، وجسم الرئيسية الجديد (شريط التنبيهات، المداومون الآن
بصفحات تتقلّب، الجوالات المتصلة) والبيانات الجديدة من homefeed."""
import json
import os
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
from PySide6.QtCore import QRectF
from PySide6.QtGui import QImage, QPainter
from PySide6.QtWidgets import QApplication

app = QApplication.instance() or QApplication([])

from zkdesk import homefeed, schema  # noqa: E402
from zkdesk.gui import homecards, royal, theme  # noqa: E402
from zkdesk.repo import Repo  # noqa: E402
from zkdesk.sqlsrv import Db  # noqa: E402


def _repo():
    db = Db.sqlite(); schema.create(db); return Repo(db, bytes(range(32)))


def test_royal_circle_both_modes_and_lux():
    for dark in (False, True):
        for lux in (False, True):
            im = QImage(320, 320, QImage.Format_ARGB32); im.fill(0); p = QPainter(im)
            r = royal.paint(p, QRectF(0, 0, 320, 320), 1.5, "v", dark, lux); p.end()
            assert abs(r.width() - r.height()) < .5 and r.width() > 280
            face = im.pixelColor(160, 160)
            assert (face.lightness() < 110) == dark                  # ليلي كحلي، نهاري عاجي
    assert royal._CACHE                                              # النقوش مخزّنة (لا تُعاد كل إطار)


def test_phones_backup_docs_panels():
    r = _repo()
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    r.set_setting("mobile_emp_devices", json.dumps({"a": {"emp_id": 1, "name": "أ", "dev": "G", "ip": "192.168.1.5", "last_seen": now, "active": True},
                                                   "b": {"emp_id": 2, "name": "ب", "dev": "R", "ip": "8.8.8.8", "last_seen": now, "active": True}}))
    r.set_setting("mobile_devices", json.dumps({"m": {"name": "مدير", "dev": "i", "ip": "9.9.9.9", "last_seen": "", "active": True, "perms": None}}))
    ph = homefeed.phones_panel(r)
    assert ph["inside"] == 1 and ph["outside"] == 2 and ph["mgr"] == 1 and len(ph["list"]) == 3
    assert isinstance(homefeed.backup_panel(), list)
    assert homefeed.docs_panel(r, date.today()) == []


def test_home_body_fill_and_paging():
    theme.apply(app, False)
    hb = homecards.HomeBody2(); now = datetime.now()
    base = {"code": "1", "dept": "x", "dept_id": 1, "first": now - timedelta(hours=2), "last": None, "open_from": now - timedelta(hours=2), "closed_sec": 0.0,
            "today_sec": 0.0, "late": 0, "day_req": 8, "day_pct": 25.0, "day_done": False, "month_hours": 50.0, "limit": 160.0, "month_pct": 30.0,
            "month_over": False, "over_hours": 0.0, "over_cost": 0.0, "forgot": False, "month_warn": False, "under": 0, "hours": 1.0, "req_sofar": 0}
    items = [dict(base, id=k, name="موظف %d" % k, state="in") for k in range(40)] + [dict(base, id=99, name="غائب", state="none", open_from=None)]
    items[0]["forgot"] = True; items[1].update(month_over=True, over_hours=3.0, over_cost=90.0)
    feed = {"week": [], "security": {"attempts": 1, "banned": 0, "phones": 0}, "devices": {"devices": [], "interval": 0, "next": ""},
            "phones": {"list": [], "inside": 0, "outside": 0, "mgr": 0, "attempts": 1, "banned": 0}, "backup": [], "docs": []}
    pend = [{"icon": "leave", "title": "طلبات إجازة", "sub": "", "value": 2, "target": "leaves"}]
    hb.duty.set_view("all")                                                               # 100.39.0: الافتراضي صار «حسب الأقسام»
    hb.fill_all(feed, items, pend)
    assert len(hb.duty.grid.items) == 40 and hb.duty.grid.pages() == 3                 # 15 بكل صفحة
    hb.duty.grid.go(1); assert hb.duty.grid.page == 1
    assert hb.strip.missing.num.text() == "1" and hb.strip.absent.num.text() == "1" and hb.strip.requests.num.text() == "2"
    hb.duty.set_mode("over"); assert len(hb.duty.grid.items) == 1
    hb.resize(1400, 1100); hb.show(); app.processEvents(); hb.grab(); hb.hide()
