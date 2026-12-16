"""100.41.0 — الرئيسية: وضع التعديل، معرض الأدوات، أيقونات الاختصار، وأكثر من لوحة لكل مستخدم."""
import json
import os
import re
from datetime import date, datetime, timedelta

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

from zkdesk import homeboards, homewidgets, i18n, perms, uiprefs

HERE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
AR = re.compile("[؀-ۿ]")
ADMIN = {"id": 1, "username": "admin", "full_name": "مدير", "role": "admin", "perms": "*"}


class FakeRepo:
    def __init__(self):
        self.d = {}

    def setting(self, k, default=""):
        return self.d.get(k, default)

    def set_setting(self, k, v):
        self.d[k] = v


# ---------------------------------------------------------------- اللوحات والأيقونات (بلا واجهة)
def test_shortcut_clean_rejects_garbage_and_emoji():
    s = homeboards.clean_shortcut({"icon": "💰", "color": "red", "shape": "blob", "size": "XXL", "badge": "x", "key": "F13",
                                   "action": "page:payroll; DROP TABLE", "name": "x" * 80})
    assert s["icon"] in homeboards.ICON_CHOICES and s["color"] in homeboards.COLORS
    assert s["shape"] == "round" and s["size"] == "M" and s["badge"] == "" and s["key"] == "" and s["action"] == ""
    assert len(s["name"]) == 30
    assert homeboards.clean_shortcut({"action": "act:pull"})["action"] == "act:pull"
    assert not any(AR.search(i) or ord(max(i)) > 127 for i in homeboards.ICON_CHOICES)


def test_shortcuts_unique_keys_order_and_folders():
    b = {"shortcuts": []}
    a = homeboards.add_shortcut(b, {"name": "A", "action": "act:pull", "key": "Ctrl+1"})
    c = homeboards.add_shortcut(b, {"name": "B", "action": "page:payroll", "key": "Ctrl+1"})
    d = homeboards.add_shortcut(b, {"name": "C", "action": "page:leaves"})
    assert [x["id"] for x in b["shortcuts"]] == ["s1", "s2", "s3"]
    assert a["key"] == "" and c["key"] == "Ctrl+1"                         # اختصار كيبورد واحد لكل أيقونة
    homeboards.move_shortcut(b, d["id"], a["id"])
    assert [x["id"] for x in b["shortcuts"]] == ["s3", "s1", "s2"]
    f = homeboards.group_shortcut(b, "s2", "s3", "مالية")
    g = homeboards.groups(b)
    assert g[0][0] == "folder" and g[0][1] == f and [x["id"] for x in g[0][2]] == ["s3", "s2"] and g[1] == ("one", a)
    homeboards.ungroup(b, "s2")
    assert all(x[0] == "one" for x in homeboards.groups(b))                  # مجلد بأيقونة وحدة = أيقونة عادية
    homeboards.update_shortcut(b, "s1", {"name": "Z", "action": "act:lock", "key": "Ctrl+1"})
    keys = {x["id"]: x["key"] for x in b["shortcuts"]}
    assert keys == {"s1": "Ctrl+1", "s2": "", "s3": ""}
    homeboards.remove_shortcut(b, "s1")
    assert len(b["shortcuts"]) == 2
    for _ in range(homeboards.MAX_SHORTCUTS):
        homeboards.add_shortcut(b, {"name": "n"})
    assert len(b["shortcuts"]) == homeboards.MAX_SHORTCUTS and homeboards.add_shortcut(b, {}) is None


def test_badge_counts_from_existing_feed_only():
    feed = {"pending": [{"target": "leaves", "value": 3}, {"target": "overtime", "value": "2"}, {"target": "leaves", "value": 1, "chip": True}]}
    items = [{"state": "none"}, {"state": "in", "late": True, "forgot": True}, {"state": "in"}]
    c = homeboards.badge_counts(feed, items)
    assert c["leaves"] == 3 and c["overtime"] == 2 and c["absent"] == 1 and c["late"] == 1 and c["missing"] == 1


def test_grid_add_settle_move_resize():
    b = {"widgets": []}
    w1 = homeboards.add_widget(b, "clock", w=6, h=2); w2 = homeboards.add_widget(b, "notes", w=6, h=2); w3 = homeboards.add_widget(b, "payday", w=12, h=2)
    assert (w1["x"], w1["y"]) == (0, 0) and (w2["x"], w2["y"]) == (6, 0) and w3["y"] == 2
    homeboards.place_widget(b, w3["id"], 0, 0)                               # الهابط فوق الآخرين يدفعهم للأسفل
    assert w3["y"] == 0 and w1["y"] == 2 and w2["y"] == 2
    homeboards.resize_widget(b, w1["id"], 99, 3)
    assert w1["w"] == 12 and w1["h"] == 3 and w2["y"] >= w1["y"] + w1["h"]
    ws = b["widgets"]
    assert not any(homeboards._hit(a, c) for a in ws for c in ws if a is not c)
    homeboards.remove_widget(b, w3["id"])
    assert min(w["y"] for w in b["widgets"]) == 0 and homeboards.rows_used(b) == 3 + 2
    assert homeboards.clean_widget({"key": "k", "x": 50, "w": "zz"})["x"] <= homeboards.COLS - 3


def test_boards_presets_persist_per_user_and_locked_role_board():
    r = FakeRepo(); u = {"id": 5, "role": "accountant"}
    d = homeboards.load(r, u)
    assert [b["id"] for b in d["boards"]] == ["home"] and d["active"] == "home"
    fin = homeboards.add_board(d, "المالية", "finance"); duty = homeboards.add_board(d, "", "duty")
    assert fin["preset"] == "finance" and fin["widgets"] and fin["shortcuts"] and duty["name"]
    homeboards.rename_board(d, fin["id"], "  الفلوس  "); d["active"] = fin["id"]
    homeboards.save(r, u, d)
    assert "ui_boards_5" in r.d and json.loads(r.d["ui_boards_5"])["active"] == fin["id"]
    d2 = homeboards.load(r, u)
    assert homeboards.board(d2, fin["id"])["name"] == "الفلوس" and d2["active"] == fin["id"]
    assert homeboards.load(r, {"id": 6, "role": "accountant"})["boards"][0]["shortcuts"] == []   # كل مستخدم لحاله
    # المدير ينشر لوحة مقفلة لدور المحاسب
    assert homeboards.set_role_board(r, "accountant", fin)
    d3 = homeboards.load(r, {"id": 6, "role": "accountant"})
    lk = [b for b in d3["boards"] if b.get("locked")]
    assert len(lk) == 1 and lk[0]["role"] == "accountant" and lk[0]["widgets"]
    homeboards.rename_board(d3, lk[0]["id"], "x"); homeboards.remove_board(d3, lk[0]["id"])
    assert homeboards.board(d3, lk[0]["id"])["name"] == "الفلوس"             # المقفلة لا تتعدّل ولا تنحذف من المستخدم
    homeboards.save(r, {"id": 6, "role": "accountant"}, d3)
    assert "locked" not in r.d["ui_boards_6"]                                  # لا تُنسخ للمستخدم
    assert not [b for b in homeboards.load(r, {"id": 7, "role": "user"})["boards"] if b.get("locked")]
    homeboards.drop_role_board(r, "accountant", "الفلوس")
    assert not homeboards.role_boards(r, "accountant")
    homeboards.remove_board(d2, "home"); homeboards.remove_board(d2, fin["id"])
    assert homeboards.board(d2, "home") and d2["active"] == "home"
    for _ in range(20):
        homeboards.add_board(d2, "x")
    assert len(d2["boards"]) == homeboards.MAX_BOARDS


def test_boards_normalize_survives_garbage():
    assert homeboards.normalize("junk") == homeboards.default()
    r = FakeRepo(); r.d["ui_boards_3"] = "{not json"
    assert homeboards.load(r, {"id": 3})["boards"][0]["id"] == "home"
    d = homeboards.normalize({"active": "nope", "boards": [{"kind": "grid", "id": "b1", "widgets": [{"key": "clock", "x": -5, "h": 99}, {"x": 1}]},
                                                       {"kind": "grid", "id": "b1"}, 7, {"kind": "home", "id": "zz", "shortcuts": [{"icon": "?"}]}]})
    ids = [b["id"] for b in d["boards"]]
    assert ids[0] == "home" and len(set(ids)) == len(ids) and d["active"] == "home"
    g = homeboards.board(d, "b1")
    assert len(g["widgets"]) == 1 and g["widgets"][0]["x"] == 0 and g["widgets"][0]["h"] == 12


def test_uiprefs_keeps_gallery_cards_and_duty_side():
    p = uiprefs.normalize({"duty_side": "start", "custom": [{"id": "c_1", "wkey": "payroll_cost", "row": "strip"}]})
    assert p["duty_side"] == "start" and p["custom"] and p["custom"][0]["wkey"] == "payroll_cost"
    assert uiprefs.normalize({"duty_side": "middle"})["duty_side"] == "end"


# ---------------------------------------------------------------- معرض الأدوات
def test_gallery_has_all_categories_and_respects_perms():
    allw = homewidgets.available(lambda s: True)
    assert len(allw) >= 30 and {m["cat"] for m in allw} >= {"att", "fin", "emp", "dev", "appr", "rep", "gen"}
    nopay = homewidgets.available(lambda s: s not in ("payroll", "payclose", "loans"))
    keys = {m["key"] for m in nopay}
    assert not keys & {"payroll_cost", "payroll_by_dept", "payday", "open_loans", "loan_requests", "payroll_state"}
    assert {"clock", "notes", "holidays"} <= keys
    assert {m["key"] for m in homewidgets.available(lambda s: False)} == {"clock", "notes", "holidays", "shortcuts"}
    assert [m["key"] for m in homewidgets.search(allw, "رواتب")][:1] == ["payroll_cost"]
    assert all(m["cat"] == "dev" for m in homewidgets.search(allw, "", "dev"))
    assert homewidgets.ttl("payroll_cost") >= 600 and homewidgets.ttl("ot_pending") <= 30
    for m in allw:                                                            # كل أداة لها أيقونة خطية لا إيموجي
        from zkdesk.gui import design2
        assert m["icon"] in design2.ICONS, m


def _repo():
    from test_v100350 import _repo as mk
    return mk()


def test_widget_loaders_on_real_db_and_recent_changes():
    r = _repo(); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*")
    did = r.add_department("المبيعات")
    eid = r.add_employee(code="1", name_ar="أحمد", dept_id=did)
    r.db.x("UPDATE employees SET birth_date=? WHERE id=?", ("1990-%s-05" % date.today().strftime("%m"), eid))
    r.save_device(None, "بوابة", "192.168.1.201")
    r.log_change("سارة", "employee", eid, eid, "عدّلت بصمة", "", "x")
    rc = r.recent_changes(5)
    assert rc and rc[0]["usr"] == "سارة" and rc[0]["emp_name"] == "أحمد"
    for m in homewidgets.available(lambda s: True):
        if m["kind"] in ("num", "list", "bars", "approve"):
            out = homewidgets.load(r, m["key"])
            assert isinstance(out, dict), m["key"]
    assert homewidgets.load(r, "headcount")["value"] == "1"
    assert homewidgets.load(r, "birthdays")["rows"][0][0] == "أحمد"
    assert homewidgets.load(r, "by_dept")["bars"] == [("المبيعات", 1)]
    assert homewidgets.load(r, "recent_changes")["rows"][0][0].startswith("سارة")
    assert homewidgets.load(r, "devices")["value"] == 1
    assert homewidgets.load(r, "ot_pending")["off"] is True
    pc = homewidgets.load(r, "payroll_cost")
    assert "value" in pc and pc["unit"] == "صافي"


def test_recent_changes_respects_department_scope():
    r = _repo()
    a = r.add_department("أ"); b = r.add_department("ب")
    e1 = r.add_employee(code="1", name_ar="س", dept_id=a); e2 = r.add_employee(code="2", name_ar="ص", dept_id=b)
    r.log_change("u", "employee", e1, e1, "f1", "", ""); r.log_change("u", "employee", e2, e2, "f2", "", "")
    r.scope = {a}
    # 100.41.0 (سجل التعديلات): إضافة الموظف نفسها صارت سطر بالسجل — المهم إنه ما بيطلع شي من قسم ب
    assert [c["field"] for c in r.recent_changes(10) if c["field"] != "إضافة موظف"] == ["f1"]
    assert {c["emp_id"] for c in r.recent_changes(10)} == {e1}
    r.scope = None
    assert [c["field"] for c in r.recent_changes(1)] == ["f2"]


def test_quick_overtime_approve():
    from zkdesk import otreq
    r = _repo(); eid = r.add_employee(code="1", name_ar="أحمد")
    otreq.set_enabled(r, True, "admin")
    emp = next(e for e in r.employees() if e["id"] == eid)
    rid = otreq.add(r, emp, date.today().isoformat(), 2)
    out = homewidgets.load(r, "ot_pending")
    assert out["off"] is False and out["items"][0]["id"] == rid
    homewidgets.approve_ot(r, rid, "admin")
    assert otreq.get(r, rid)["status"] == "approved" and homewidgets.load(r, "ot_pending")["items"] == []


# ---------------------------------------------------------------- الترجمة
def test_new_strings_have_english():
    import ast
    from test_v100313_fit_lang import _t_literals
    missing = []
    for rel in ("zkdesk/gui/homeboard.py", "zkdesk/gui/homeedit.py", "zkdesk/homeboards.py", "zkdesk/homewidgets.py"):
        path = os.path.join(HERE, rel)
        tree = ast.parse(open(path, encoding="utf-8").read())
        docs = {id(e.value) for e in ast.walk(tree) if isinstance(e, ast.Expr) and isinstance(e.value, ast.Constant)}
        for n in ast.walk(tree):
            if isinstance(n, ast.Constant) and isinstance(n.value, str) and id(n) not in docs and AR.search(n.value) and AR.search(i18n.T(n.value, "en")):
                missing.append((rel, n.value))
    for s in _t_literals(os.path.join(HERE, "zkdesk/gui/app.py")):
        if AR.search(s) and AR.search(i18n.T(s, "en")) and s not in ("تغيير اللغة / Switch language", "الاتصال بالسيرفر منقطع — يعيد المحاولة تلقائياً، والبيانات المحفوظة سليمة"):
            missing.append(("app.py", s))
    assert not missing, missing[:10]


def test_no_emoji_in_new_ui_modules():
    emoji = re.compile("[\U0001F300-\U0001FAFF☀-⛿]")
    for rel in ("zkdesk/gui/homeboard.py", "zkdesk/gui/homeedit.py", "zkdesk/homeboards.py", "zkdesk/homewidgets.py"):
        assert not emoji.search(open(os.path.join(HERE, rel), encoding="utf-8").read()), rel


# ---------------------------------------------------------------- الواجهة
def _win(user=None):
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import pages, theme
    from zkdesk.gui import app as gui
    from test_v100350 import FakeLic
    pages.SYNC = True
    qa = QApplication.instance() or QApplication([]); theme.apply(qa)
    r = _repo(); r.add_user("admin", "مدير", "Str0ng-Passw0rd!x", "admin", "*"); r.set_setting("notif_tmr", "0")
    r.add_employee(code="1", name_ar="أحمد")
    w = gui.MainWindow(r, FakeLic(), user or ADMIN)
    w.show(); _pump(); w.resize(1366, 768); _pump()
    return qa, r, w


def _pump(n=6):
    from PySide6.QtCore import QCoreApplication
    for _ in range(n):
        QCoreApplication.processEvents()


def _close(w):
    from test_v100350 import _close as c
    c(w)


@pytest.fixture
def no_dialogs(monkeypatch):
    from zkdesk.gui import pages
    said = []
    monkeypatch.setattr(pages, "say", lambda *a, **k: said.append(a[1] if len(a) > 1 else ""))
    monkeypatch.setattr(pages, "ask", lambda *a, **k: True)
    return said


def test_home_default_unchanged_and_edit_mode_save_cancel(no_dialogs):
    qa, r, w = _win()
    try:
        hb = w.homebody
        assert w.cur == "home" and not hb.shortcuts.isVisible() and w.board_tabs.isVisible()
        geo = hb.duty.geometry()
        ed = w.open_home_editor(); _pump()
        assert ed is not None and ed.bar.isVisible() and ed.layer.isVisible()
        keys = [b["key"] for b in ed.blocks(ed.host())]
        assert "duty" in keys and len(keys) >= 4
        # إضافة أداة من المعرض وأيقونة، ثم إلغاء → كل شيء كما كان
        ed.add_widget("payroll_cost")
        assert no_dialogs and not ed.p["custom"]                                   # الصف ممتلئ بـ1366: لازم تنسحب فوق بطاقة
        miss = hb.cards["missing"]; ed.add_widget("payroll_cost", miss.mapToGlobal(miss.rect().center()))
        assert ed._state("missing")["vis"] is False                                # حلّت مكانها
        homeboards.add_shortcut(homeboards.board(ed.d, "home"), {"name": "سحب", "action": "act:pull", "icon": "clockin"})
        ed.live(); _pump()
        assert any(s.get("wkey") == "payroll_cost" for s in ed.p["custom"]) and hb.shortcuts.isVisible()
        ed.cancel(); _pump()
        assert w._home_editor is None and not hb.shortcuts.isVisible()
        assert not any(s.get("wkey") for s in uiprefs.load(r, ADMIN)["custom"]) and hb.duty.geometry() == geo
        # مرة ثانية مع حفظ → محفوظ بإعدادات القاعدة للمستخدم
        ed = w.open_home_editor(); _pump(); ed.add_widget("payroll_cost", miss.mapToGlobal(miss.rect().center()))
        homeboards.add_shortcut(homeboards.board(ed.d, "home"), {"name": "سحب", "action": "act:pull", "icon": "clockin", "key": "Ctrl+1"})
        ed.hide("quick"); ed.live(); ed.save(); _pump()
        p = uiprefs.load(r, ADMIN)
        assert any(s.get("wkey") == "payroll_cost" for s in p["custom"]) and p["cards"]["quick"]["vis"] is False
        assert homeboards.load(r, ADMIN)["boards"][0]["shortcuts"][0]["action"] == "act:pull"
        assert hb.shortcuts.isVisible() and any(q.key().toString() == "Ctrl+1" for q in w._sc_keys)
        # رجوع للشكل الأصلي
        ed = w.open_home_editor(); ed.reset(); ed.save(); _pump()
        assert not uiprefs.load(r, ADMIN)["custom"] and not homeboards.load(r, ADMIN)["boards"][0]["shortcuts"]
    finally:
        _close(w)


def test_free_boards_switch_edit_and_publish(no_dialogs, monkeypatch):
    from PySide6.QtWidgets import QInputDialog
    qa, r, w = _win()
    try:
        monkeypatch.setattr(QInputDialog, "getText", staticmethod(lambda *a, **k: ("المالية", True)))
        w.new_board("finance", "المالية"); _pump()
        bid = w.boards["active"]; v = w._board_views[bid]
        assert bid != "home" and w.home_stack.currentWidget() is v._scroll and len(v.cards) >= 4 and not v.bar.isHidden()
        assert homeboards.load(r, ADMIN)["active"] == bid
        ed = w.open_home_editor(); _pump()
        n = len(ed.board()["widgets"]); ed.add_widget("clock"); _pump()
        assert len(ed.board()["widgets"]) == n + 1
        ed.save(); _pump()
        assert any(x["key"] == "clock" for x in homeboards.board(homeboards.load(r, ADMIN), bid)["widgets"])
        monkeypatch.setattr(QInputDialog, "getItem", staticmethod(lambda *a, **k: (a[3][0], True)))
        w.publish_board(bid)
        assert homeboards.role_boards(r, [k for k, _t in __import__("zkdesk.gui.homeedit", fromlist=["x"]).role_choices()][0])
        w.switch_board("home"); _pump()
        assert w.home_stack.currentIndex() == 0
        w.delete_board(bid); _pump()
        assert homeboards.board(w.boards, bid) is None
    finally:
        _close(w)


def test_locked_board_is_view_only_for_role_user(no_dialogs):
    qa, r, w = _win()
    try:
        b = homeboards.add_board({"boards": []}, "لوحة المحاسب", "finance")
        homeboards.set_role_board(r, "user", b)
    finally:
        _close(w)
    from PySide6.QtWidgets import QApplication
    from zkdesk.gui import app as gui
    from test_v100350 import FakeLic
    r.add_user("acc", "محاسب", "Str0ng-Passw0rd!x", "user", "reports")
    u = dict(r.db.one("SELECT * FROM users WHERE username=?", ("acc",)))
    w2 = gui.MainWindow(r, FakeLic(), u); w2.show(); _pump(); w2.resize(1366, 768); _pump()
    try:
        lk = [x for x in w2.boards["boards"] if x.get("locked")]
        assert lk
        uiprefs.set_perm(r, u["id"], "full")
        w2.switch_board(lk[0]["id"]); _pump()
        assert w2.open_home_editor() is None and no_dialogs                     # للعرض فقط
        assert not any(m["key"].startswith("payroll") for m in homewidgets.available(w2.can_sec))
    finally:
        _close(w2)


def test_shortcut_actions_and_run_respect_perms(no_dialogs, monkeypatch):
    qa, r, w = _win()
    try:
        acts = {k for k, _t, _i in w.shortcut_actions()}
        assert {"act:pull", "page:payroll", "report:committed"} <= acts
        opened = []
        monkeypatch.setattr(w, "_home_open", lambda k: opened.append(k))
        w.run_shortcut({"action": "page:payroll"})
        assert opened == ["payroll"]
        w.can_sec = lambda k: k != "payroll"
        assert "page:payroll" not in {k for k, _t, _i in w.shortcut_actions()}
        w.run_shortcut({"action": "page:payroll"})
        assert opened == ["payroll"] and no_dialogs                              # بلا صلاحية: رسالة، لا فتح
        w.can_sec = lambda k: False
        w.approve_ot(1)
        assert len(no_dialogs) == 2
    finally:
        _close(w)


@pytest.mark.parametrize("dark", [False, True])
def test_render_light_dark_with_shortcuts_dialog_and_gallery(no_dialogs, dark):
    from PySide6.QtGui import QPixmap
    from zkdesk.gui import theme
    from zkdesk.gui.homeboard import ShortcutDialog, ShortcutTile
    qa, r, w = _win()
    try:
        if dark:
            w.apply_appearance(True); _pump()
        assert theme.DARK is dark
        ed = w.open_home_editor(); _pump()
        b = homeboards.board(ed.d, "home")
        for i, shape in enumerate(("round", "circle", "wide")):
            homeboards.add_shortcut(b, {"name": "اختصار %d" % i, "action": "act:pull", "icon": "clockin", "shape": shape, "badge": "absent"})
        homeboards.group_shortcut(b, "s2", "s1", "مجلد")
        ed.add_widget("recent_changes"); ed.live(); ed.gallery.show(); _pump()
        tiles = [t for t in w.homebody.shortcuts.tiles if isinstance(t, ShortcutTile)]
        assert any(t.folder for t in tiles) and len(tiles) == 2
        assert ed.gallery.shown() and w.width() <= 1366
        pm = QPixmap(w.size()); w.render(pm); assert not pm.isNull()
        d = ShortcutDialog(w, w.shortcut_actions(), b["shortcuts"][0], ["مجلد"]); d.show(); _pump()
        d.name.setText("سحب الآن"); spec = d.result_spec()
        assert spec["name"] == "سحب الآن" and spec["action"] == "act:pull" and spec["folder"] == "مجلد"
        pm2 = QPixmap(d.size()); d.render(pm2); assert not pm2.isNull(); d.close()
        ed.cancel(); _pump()
    finally:
        if dark:
            w.apply_appearance(False)
        _close(w)


def test_home_fits_1366x768_without_horizontal_scroll(no_dialogs):
    qa, r, w = _win()
    try:
        ed = w.open_home_editor(); b = homeboards.board(ed.d, "home")
        for i in range(10):
            homeboards.add_shortcut(b, {"name": "أيقونة طويلة الاسم %d" % i, "action": "act:pull", "icon": "star", "shape": "wide"})
        ed.live(); ed.save(); _pump()
        hb = w.homebody
        assert hb.width() <= w.width() and hb.shortcuts.width() <= hb.width()
        vis = [t for t in hb.shortcuts.tiles if t.isVisible()]
        assert vis and all(t.geometry().right() <= hb.shortcuts.width() + 1 for t in vis)
    finally:
        _close(w)
