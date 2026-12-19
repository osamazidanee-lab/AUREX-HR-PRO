"""100.41.0 — الترقية من 100.40.0: ما بيضيع إشي وما بينكسر إشي.

القاعدة القديمة حقيقية: tests/data/v100400_fixture.json.gz انبنت بكود 100.40.0 نفسه (make_v100400_fixture.py) —
صفوفها الخام (مشفّرة بمفتاح الاختبار) + مخرجات 100.40.0 المتوقعة (الرواتب، التقارير، سجل التعديلات، التخطيطات) +
نسخة احتياطية حقيقية من 100.40.0. بنحمّلها بشكل جداول 100.40.0 بالضبط وبنفتحها بـ 100.41.0.
كل اختبار بيلمس القاعدة بيشتغل على SQLite، وعلى SQL Server كمان لما يكون ZK_TEST_MSSQL موجود (بناء ويندوز على GitHub)."""
import base64
import contextlib
import gzip
import json
import os
import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from datetime import date

import pytest

from zkdesk import (attendance as A, backup, changelog, fieldperms, finrules, health, homeboards, netsys, perms, schema,
                    summary, uiprefs)
from zkdesk.repo import Repo, _fit16
from zkdesk.sqlsrv import Db

KEY = bytes(range(32))
KEY2 = bytes(range(1, 33))
HERE = os.path.dirname(os.path.abspath(__file__))
with gzip.open(os.path.join(HERE, "data", "v100400_fixture.json.gz"), "rt", encoding="utf-8") as _f:
    FIX = json.load(_f)
EXP = FIX["expected"]
TODAY = date.fromisoformat(FIX["today"])
NEW_CHG = {c for c, _m, _l in schema.CHG_NEW}
BACKENDS = ["sqlite"] + (["mssql"] if os.environ.get("ZK_TEST_MSSQL") else [])


# ------------------------------------------------------------------ أدوات
@contextlib.contextmanager
def old_shape():
    """شكل جداول 100.40.0 بالضبط: بلا users.field_perms، بلا أعمدة change_log الجديدة، بلا فهارس ix_chg_*."""
    real = (schema.USER_NEW, schema.CHG_NEW, health.INDEXES)
    schema.USER_NEW = [c for c in schema.USER_NEW if c[0] != "field_perms"]
    schema.CHG_NEW = []
    health.INDEXES = tuple(i for i in health.INDEXES if not i[0].startswith("ix_chg_"))
    try:
        yield
    finally:
        schema.USER_NEW, schema.CHG_NEW, health.INDEXES = real


def _drop_all_mssql(d):
    for r in d.q("SELECT OBJECT_NAME(parent_object_id) AS t, name FROM sys.foreign_keys"):
        d.x("ALTER TABLE [%s] DROP CONSTRAINT [%s]" % (r["t"], r["name"]))
    for r in d.q("SELECT name FROM sys.tables"):
        d.x("DROP TABLE [%s]" % r["name"])


def fresh_db(kind):
    if kind == "sqlite":
        return Db.sqlite()
    d = Db.mssql(os.environ["ZK_TEST_MSSQL"])
    _drop_all_mssql(d)
    return d


def _load_rows(db, tables):
    """يحط صفوف خام (بأرقام id نفسها) بالجداول — نفس طريقة netsys.migrate."""
    ms = db.kind == "mssql"
    with db.admin() as raw:
        cur = raw.cursor()
        if not ms:
            cur.execute("PRAGMA foreign_keys=OFF")
        for t in tables:
            if ms:
                cur.execute("ALTER TABLE [%s] NOCHECK CONSTRAINT ALL" % t)
            cur.execute("DELETE FROM %s" % t)
        for t, rows in tables.items():
            if not rows:
                continue
            cols = list(rows[0])
            ident = ms and "id" in cols and backup._is_identity(cur, t)
            if ident:
                cur.execute("SET IDENTITY_INSERT %s ON" % t)
            sql = "INSERT INTO %s(%s) VALUES(%s)" % (t, ",".join(("[%s]" % c) if ms else c for c in cols), ",".join("?" * len(cols)))
            for r in rows:
                cur.execute(sql, tuple(r[c] for c in cols))
            if ident:
                cur.execute("SET IDENTITY_INSERT %s OFF" % t)
        if ms:
            for t in tables:
                cur.execute("ALTER TABLE [%s] CHECK CONSTRAINT ALL" % t)
        else:
            cur.execute("PRAGMA foreign_keys=ON")
        raw.commit()


def old_db(kind):
    """قاعدة 100.40.0 (شكلها وبياناتها) قبل ما يفتحها 100.41.0."""
    db = fresh_db(kind)
    with old_shape():
        schema.create(db, force=True)
    _load_rows(db, FIX["tables"])
    return db


def upgraded(kind):
    db = old_db(kind)
    assert schema.create(db) is True
    r = Repo(db, KEY); r.actor = "admin"
    return r


def _cols(db, t):
    return set(netsys._columns(db, t))


def _users(r):
    return {u["username"]: u for u in r.db.q("SELECT * FROM users")}


def _add_new_data(r):
    """بيانات 100.41.0 الجديدة كلها: سطور موقّعة بسبب وجهاز وبيانات تراجع، صلاحيات حقول، لوحات، تقارير، نظام مالي، المداومين."""
    us = _users(r)
    e = r.db.one("SELECT * FROM employees WHERE code=?", ("101",))
    r.log_emp_edit(r._employee_any(e["id"]), {"job_title": "مدير مبيعات"}, "admin")
    r.update_employee(e["id"], job_title="مدير مبيعات")
    p = r.db.q("SELECT id FROM punches WHERE code=? ORDER BY ts DESC", ("101",))[0]
    r.edit_punch(p["id"], "2026-12-15 08:01", None, "نسي يبصم بالوقت الصح", "admin")
    r.set_user_extra(us["payonly"]["id"], {"field_perms": json.dumps({"base_salary": fieldperms.MASK, "phone": fieldperms.HIDDEN})})
    hb = homeboards.add_board(homeboards.load(r, us["admin"]), "المالية", "finance")
    homeboards.save(r, us["admin"], hb)
    uiprefs.save_duty(r, us["hruser"], {"mode": "tiles", "late_color": False})
    old = finrules.snapshot(r)
    finrules.save(r, dict(old, approve_limit=750.0, cost_centers="فرع رام الله\nفرع نابلس", net_round=0.5), old, "admin")
    r.set_setting("rep_layout", json.dumps({"daily": {"cols": ["name", "in"]}}))
    r.set_setting("rep_sched", json.dumps({"payroll": {"freq": "monthly", "day": 1}}))
    fieldperms.set_channel(r, {"net_pay": fieldperms.HIDDEN})
    return us


# ------------------------------------------------------------------ 1) الترقية
def test_old_shape_is_exactly_100400():
    db = old_db("sqlite")
    for t, cols in FIX["cols"].items():
        assert [c["name"] for c in db.q("PRAGMA table_info(%s)" % t)] == cols, t
    have = sorted(x["name"] for x in db.q("SELECT name FROM sqlite_master WHERE type='index' AND name NOT LIKE 'sqlite_%'"))
    assert have == FIX["indexes"]


@pytest.mark.parametrize("kind", BACKENDS)
def test_schema_upgrade_adds_everything_and_is_idempotent(kind):
    r = upgraded(kind)
    assert NEW_CHG <= _cols(r.db, "change_log") and "field_perms" in _cols(r.db, "users")
    assert not health.missing_indexes(r.db)                        # ix_chg_* انعملت
    assert schema.create(r.db, force=True) is True                 # مرة تانية: ولا خطأ
    assert schema.up_to_date(r.db)
    for t, rows in FIX["tables"].items():                          # ولا صف ضاع
        extra = " WHERE k <> 'cfg_lone_rest_from'" if t == "meta" else ""   # 100.51.1: تاريخ بدء قاعدة «بصمة يوم الراحة» يُحفظ عند أول فتح
        assert int(r.db.one("SELECT COUNT(*) AS n FROM %s%s" % (t, extra))["n"]) == len(rows), t
    u = r.db.one("SELECT field_perms FROM users WHERE username='hruser'")
    assert u["field_perms"] == ""                                  # فارغ = نفس السلوك القديم
    c = r.db.one("SELECT pc, reason, undo_of, meta, prev, mac FROM change_log WHERE id=1")
    assert (c["pc"], c["reason"], int(c["undo_of"]), c["meta"], c["prev"], c["mac"]) == ("", "", 0, "", "", "")


@pytest.mark.parametrize("kind", BACKENDS)
def test_payroll_byte_identical_open_and_closed_months(kind):
    r = upgraded(kind)
    for m, exp in EXP["pay"].items():
        got = A.month_all(r, m, today=TODAY)
        assert [x["emp"]["code"] for x in got] == [x["code"] for x in exp]
        for a, b in zip(exp, got):
            old = {k: b["pay"][k] for k in a["pay"]}
            assert json.dumps(old, sort_keys=True) == json.dumps(a["pay"], sort_keys=True), (m, a["code"])
            assert b["pay"]["late_ded"] == 0.0 and b["pay"]["round_diff"] == 0.0     # خصم التأخير مطفي، بلا تقريب
    for m, st in EXP["state"].items():                             # المقفل بلقطته، والمدفوع بحالته
        assert json.dumps(r.payroll_state(m), sort_keys=True, default=str) == json.dumps(st, sort_keys=True, default=str)
    assert finrules.month_ctx(r, "2026-09") == (0.0, finrules.LATE_OFF)
    import re as _re
    nums = lambda t: _re.findall(r"\d[\d.,:/-]*", t)               # 101.0.0: الأرقام نفسها بالترتيب (الإيموجي انشالت من نص التقرير)
    for m, txt in EXP["report"].items():
        assert nums(summary.monthly_payroll_report(r, m)) == nums(txt)
    assert nums(summary.employee_card_text(r, "101", "2026-11")) == nums(EXP["card"])


@pytest.mark.parametrize("kind", BACKENDS)
def test_old_change_log_rows_display_and_verify_as_pre_signature(kind):
    r = upgraded(kind)
    old = EXP["changes"]
    got = r.change_log(None, 1000)
    assert [{k: x.get(k) for k in old[0]} for x in got] == old
    page = r.change_page(None, 0, 200)
    assert len(page) == len(old)
    assert all(p["pc"] == "" and p["reason"] == "" and not p["can_undo"] and not p["undone"] for p in page)
    assert {p["old_val"] for p in page} == {o["old_val"] for o in old} and "؟" not in {p["new_val"] for p in page}
    v = r.change_verify()
    assert v["ok"] and v["keyed"] and v["legacy"] == len(old) and v["checked"] == 0 and not v["broken"]
    assert "قبل التوقيع" in changelog.verify_text(v) and "تحذير" not in changelog.verify_text(v)
    _add_new_data(r)                                               # بعد الترقية: سطور جديدة موقّعة فوق القديمة
    v = r.change_verify()
    assert v["ok"] and v["checked"] >= 2 and v["legacy"] == len(old) and v["unsigned"] == 0
    # جهاز فرعي لسا على 100.40.0 بيكتب سطر بلا توقيع: تحذير «غير موقّع» مش «تلاعب»
    r.db.insert("change_log", {"ts": "2026-12-16 10:00:00", "usr": "branch", "entity": "emp", "ref_id": 1, "emp_id": 1, "field": "x",
                               "old_val": "", "new_val": ""})
    v = r.change_verify()
    assert v["ok"] and v["unsigned"] == 1 and not v["broken"]


@pytest.mark.parametrize("kind", BACKENDS)
def test_users_keep_same_permissions_and_visible_fields(kind):
    r = upgraded(kind)
    us = _users(r)
    for name, p in EXP["parse"].items():
        assert sorted(perms.parse(us[name])) == p, name
    old = {u["username"]: u for u in EXP["users"]}
    for u in r.users():
        assert {k: u[k] for k in old[u["username"]]} == old[u["username"]] and u["field_perms"] == ""
    assert fieldperms.levels(us["admin"]) is None
    for name, u in us.items():                                     # فارغ = الافتراضي المشتق من صلاحياته القديمة
        if name != "admin":
            assert fieldperms.levels(u) == fieldperms.defaults(perms.parse(u)), name
    lv = {n: fieldperms.levels(u) for n, u in us.items()}
    assert lv["hruser"]["base_salary"] == fieldperms.EDIT and lv["acc"]["net_pay"] == fieldperms.VIEW     # employees.salary
    assert lv["sup"]["base_salary"] == fieldperms.HIDDEN and lv["viewer"]["net_pay"] == fieldperms.HIDDEN  # ما كانوا يشوفوا رواتب
    assert lv["nosens"]["phone"] == fieldperms.MASK and lv["nosens"]["national_id"] == fieldperms.MASK     # employees.sensitive مسحوبة
    assert lv["sup"]["phone"] == fieldperms.EDIT                                                           # employees ← sensitive ضمناً
    # مدير مستخدمين مش مدير نظام بيقدر يحفظ حساب قديم زي ما هو (ما في «حقول أوضح من حقولك» وهمي)
    hr = dict(us["hruser"], perms=us["hruser"]["perms"] + ",users")
    for name in ("sup", "viewer"):
        g = perms.parse(us[name])
        extra = {k: us[name][k] for k in ("dept_scope", "max_amount", "login_hours", "field_perms")}
        extra["max_amount"] = 100; extra["login_hours"] = ""; extra["dept_scope"] = ""
        assert not perms.limits_error(dict(hr, max_amount=0), g, extra), name


@pytest.mark.parametrize("kind", BACKENDS)
def test_customised_home_and_duty_view_unchanged(kind):
    r = upgraded(kind)
    us = _users(r)
    for name, p in EXP["prefs"].items():
        got = uiprefs.load(r, us[name])
        p = json.loads(json.dumps(p)); p["cards"]["duty"]["size"] = "XL"    # مقاس المداومين ما كان إله أثر بـ 100.40.0 (العرض الثابت = XL)
        assert {k: got[k] for k in p if k != "v"} == {k: v for k, v in p.items() if k != "v"}, name
        assert got["duty"] == uiprefs.normalize_duty({}) and got["duty"]["mode"] == "classic" and got["duty_side"] == "end"
        assert got["cards"]["duty"]["size"] == "XL"
    assert homeboards.load(r, us["hruser"])["boards"][0]["kind"] == "home"            # «الرئيسية» = نفس الشاشة
    # التخطيط المحفوظ بـ 100.40.0 كان فيه مقاس «L» للمداومين (ما كان إله أثر): بيضل بعرضه القديم...
    raw = json.loads(r.setting("ui_prefs_%d" % us["hruser"]["id"]))
    assert raw["cards"]["duty"]["size"] == "L" and raw.get("v", 1) == 1
    # ...وبعد ما يختار مقاس بـ 100.41.0 بينحفظ وبيتطبّق
    p = uiprefs.load(r, us["hruser"]); p["cards"]["duty"]["size"] = "M"
    uiprefs.save(r, us["hruser"], p)
    assert uiprefs.load(r, us["hruser"])["cards"]["duty"]["size"] == "M"


@pytest.mark.parametrize("kind", BACKENDS)
def test_approval_limits_after_upgrade(kind):
    r = upgraded(kind)
    us = _users(r)
    # الافتراضي («حد الاعتماد» العام = 0): ولا مستخدم صار محجوب عن مبلغ كان يقدر عليه
    for name, u in us.items():
        if name != "admin":
            assert finrules.user_limit(r, u) == float(u["max_amount"] or 0), name
    assert finrules.user_limit(r, us["admin"]) == 0
    # التغيير المقصود: لما المدير يحط حد عام، اللي ما إلهم حد خاص بينطبق عليهم — وبس هم
    r.set_setting("approve_limit", "1000")
    newly = sorted(n for n, u in us.items() if n != "admin" and not float(u["max_amount"] or 0)
                   and (perms.can(perms.parse(u), "loans") or perms.can(perms.parse(u), "adjust")))
    assert newly == ["acc"]
    assert finrules.user_limit(r, us["acc"]) == 1000 and finrules.user_limit(r, us["hruser"]) == 500
    assert finrules.user_limit(r, us["payonly"]) == 1500                                # حدّه الشخصي أعلى: بيضل
    assert perms.over_limit(us["acc"], 1200, r) and not perms.over_limit(us["acc"], 1200)
    msg = finrules.limit_msg(r, finrules.user_limit(r, us["acc"]))
    assert "حد الاعتماد" in msg and "إعدادات الرواتب" in msg and "1000.00" in msg
    assert "لحسابك" in finrules.limit_msg(r, 500) and "النظام المالي" not in finrules.limit_msg(r, 500)
    # ومدير مستخدمين تحت الحد العام ما بيعطي غيره حد أكبر منه
    actor = dict(us["acc"], perms=us["acc"]["perms"] + ",users")
    g = perms.parse(us["acc"])
    ex = {"max_amount": 5000, "dept_scope": "", "login_hours": "", "field_perms": ""}
    assert not perms.limits_error(actor, g, ex)                                        # بدون الحد العام (100.40.0)
    assert "1000" in perms.limits_error(finrules.effective_actor(r, actor), g, ex)
    assert not perms.limits_error(finrules.effective_actor(r, actor), g, dict(ex, max_amount=900))


# ------------------------------------------------------------------ 2) النسخ الاحتياطي والاسترجاع والنقل
def _cfg(db):
    return {x["k"]: x["v"] for x in db.q("SELECT k, v FROM meta WHERE k LIKE 'cfg\\_%' ESCAPE '\\'")}


NEW_CFG = ("cfg_ui_boards_", "cfg_rep_layout", "cfg_rep_sched", "cfg_net_round_hist", "cfg_approve_limit", "cfg_cost_centers",
           "cfg_tg_field_perms", "cfg_ui_prefs_")


@pytest.mark.parametrize("kind", BACKENDS)
def test_full_backup_carries_all_new_data(kind):
    src = upgraded(kind)
    us = _add_new_data(src)
    blob = backup.make(src, "long-enough-pw")
    src_cfg, src_chg = _cfg(src.db), src.change_page(None, 0, 500)
    dst = Repo(fresh_db("sqlite"), KEY2)                           # جهاز تاني بمفتاح تاني
    schema.create(dst.db)
    backup.restore(dst, blob, "long-enough-pw")
    got = _cfg(dst.db)
    for k in NEW_CFG:
        assert any(x.startswith(k) for x in got), k
    assert {k: got.get(k) for k in src_cfg} == src_cfg
    assert dst.db.one("SELECT field_perms FROM users WHERE id=?", (us["payonly"]["id"],))["field_perms"] == \
        src.db.one("SELECT field_perms FROM users WHERE id=?", (us["payonly"]["id"],))["field_perms"] != ""
    chg = dst.change_page(None, 0, 500)
    key = lambda x: (x["id"], x["usr"], x["pc"], x["reason"], x["field"], x["old_val"], x["new_val"], x["op"], x["undo_of"])
    assert [key(x) for x in chg] == [key(x) for x in src_chg]
    assert any(x["reason"] == "نسي يبصم بالوقت الصح" and x["op"] == "punch_edit" and x["can_undo"] for x in chg)
    v = dst.change_verify()                                       # التوقيع مربوط بمفتاح القاعدة: المسترجع «قبل التوقيع» مش «تلاعب»
    assert v["ok"] and not v["broken"]
    dst.actor = "admin"
    pid = next(x["id"] for x in chg if x["op"] == "punch_edit")
    assert dst.undo_change(pid, "admin")                           # بيانات التراجع (meta المشفّرة) رجعت بمفتاح القاعدة الجديد
    assert dst.change_verify()["ok"]
    for m in ("2026-09", "2026-11"):
        a = [x["pay"]["net"] for x in A.month_all(src, m, today=TODAY)]
        assert [x["pay"]["net"] for x in A.month_all(dst, m, today=TODAY)] == a


@pytest.mark.parametrize("kind", BACKENDS)
def test_partial_backup_sections_carry_new_columns(kind):
    src = upgraded(kind)
    us = _add_new_data(src)
    dst = upgraded("sqlite")                                       # من القاعدة (أي نوع) لجهاز SQLite
    for sec in ("audit", "users"):
        blob = backup.make(src, "long-enough-pw", backup.SECTIONS[sec])
        backup.restore(dst, blob, "long-enough-pw", backup.SECTIONS[sec])
    assert dst.db.one("SELECT field_perms FROM users WHERE id=?", (us["payonly"]["id"],))["field_perms"] != ""
    reasons = {x["reason"] for x in dst.change_page(None, 0, 500)}
    assert "نسي يبصم بالوقت الصح" in reasons
    assert dst.change_verify()["ok"]


@pytest.mark.parametrize("kind", BACKENDS)
def test_restore_real_100400_backup_into_100410(kind):
    db = fresh_db(kind)
    schema.create(db)
    r = Repo(db, KEY2); r.actor = "admin"
    n = backup.restore(r, base64.b64decode(FIX["backup"]), FIX["backup_pw"])
    assert n == sum(len(v) for t, v in FIX["tables"].items() if t in backup.TABLES)
    assert all(u["field_perms"] == "" for u in r.users())
    assert [{k: x.get(k) for k in EXP["changes"][0]} for x in r.change_log(None, 1000)] == EXP["changes"]
    v = r.change_verify()
    assert v["ok"] and v["legacy"] == 0        # الاسترجاع بيختم الأسطر بمفتاح هالقاعدة (التراجع والفحص بيشتغلوا عليها)
    for m in ("2026-09", "2026-11"):
        exp = [x["pay"]["net"] for x in EXP["pay"][m]]
        assert [x["pay"]["net"] for x in A.month_all(r, m, today=TODAY)] == exp
    r.log_change("admin", "emp", 1, 1, "بعد الاسترجاع", "a", "b", reason="فحص")
    v = r.change_verify()
    assert v["ok"] and v["checked"] == len(EXP["changes"]) + 1


@pytest.mark.parametrize("kind", BACKENDS)
def test_migrate_sqlite_to_server_carries_new_data(kind):
    src = upgraded("sqlite")
    _add_new_data(src)
    dst_db = fresh_db(kind)
    counts = netsys.migrate(src.db, dst_db)
    assert counts["change_log"] == int(src.db.one("SELECT COUNT(*) AS n FROM change_log")["n"])
    assert not netsys.verify_copy(src.db, dst_db)
    dst = Repo(dst_db, KEY)                                        # نفس المفتاح: السلسلة نفسها بتضل سليمة
    v = dst.change_verify()
    assert v["ok"] and v["checked"] >= 2 and v["legacy"] == len(EXP["changes"])
    assert _cfg(dst_db) == _cfg(src.db)
    assert [u["field_perms"] for u in dst.users()] == [u["field_perms"] for u in src.users()]
    a = src.db.q("SELECT id, pc, reason, undo_of, meta, prev, mac FROM change_log ORDER BY id")
    assert [dict(x, undo_of=int(x["undo_of"])) for x in dst_db.q("SELECT id, pc, reason, undo_of, meta, prev, mac FROM change_log ORDER BY id")] == a


# ------------------------------------------------------------------ 3) لهجة SQL Server: كل استعلامات 100.41.0 الجديدة
@pytest.mark.parametrize("kind", BACKENDS)
def test_new_sql_paths_on_each_backend(kind):
    r = upgraded(kind)
    _add_new_data(r)
    e1 = r.db.one("SELECT id FROM employees WHERE code='101'")["id"]
    flt = [None, {"usr": "admin"}, {"emp_id": e1}, {"entity": ["punch", "emp"]}, {"entity": "punch"},
           {"d_from": "2026-01-01", "d_to": "2099-12-31"}, {"q": "موظف"}, {"q": "50%_[x]"}, {"q": "نسي"}]
    for f in flt:
        page = r.change_page(f, 0, 3)
        assert len(page) <= 3 and r.change_count(f) >= len(page)
        if page:
            assert r.change_page(f, page[-1]["id"], 3) == [x for x in r.change_page(f, 0, 50) if x["id"] < page[-1]["id"]][:3]
    assert r.change_count({"q": "50%_[x]"}) == 0 and r.change_count({"q": "نسي"}) == 1
    assert "admin" in r.change_users() and r.recent_changes(4)
    allc = r.change_count(None)
    r.scope = {r.db.q("SELECT id FROM departments ORDER BY id")[0]["id"]}               # مستخدم مقيّد بقسم
    assert 0 < r.change_count(None) < allc and len(r.change_page(None, 0, 500)) == r.change_count(None)
    r.scope = None
    # دفعة سطور بطلب واحد + تفعيل/تعطيل جماعي + تعديل/حذف/استرجاع بصمة + التراجع
    ids = [x["id"] for x in r.db.q("SELECT id FROM employees ORDER BY id")][:3]
    r.set_employees_active(ids, False, "admin"); r.set_employees_active(ids, True, "admin")
    assert r.change_count({"usr": "admin", "q": "فعّال"}) == 6
    p = r.db.q("SELECT id FROM punches WHERE ts>=? ORDER BY id", ("2026-12-01",))[0]["id"]
    cid = r.delete_punch(p, "بصمة مكررة", "admin")
    assert not r.db.one("SELECT id FROM punches WHERE id=?", (p,))
    r.undo_change(cid, "admin")
    assert r.change_page({"q": "بصمة مكررة"}, 0, 5)[0]["undone"]
    lid = r.add_leave(e1, "annual", "2026-12-20", "2026-12-21", "", "approved", "admin")
    cid = r.change_page({"entity": "leave"}, 0, 1)[0]["id"]
    r.undo_change(cid, "admin")
    assert not r.db.one("SELECT id FROM leaves WHERE id=?", (lid,))
    # سبب طويل بإيموجي (وحدتين UTF-16 لكل واحد): بينقص لحجم NVARCHAR(300) وما بيضيع السطر
    long = "😀" * 400
    cid = r.log_change("admin", "emp", e1, e1, "📌" * 70, "a", "b", reason=long)
    assert cid
    row = r.db.one("SELECT field, reason FROM change_log WHERE id=?", (cid,))
    assert len(row["reason"].encode("utf-16-le")) <= 600 and len(row["field"].encode("utf-16-le")) <= 120 and row["reason"]
    v = r.change_verify()
    assert v["ok"] and not v["broken"]
    us = _users(r)
    assert json.loads(r.db.one("SELECT field_perms FROM users WHERE id=?", (us["payonly"]["id"],))["field_perms"])["phone"] == 0


def test_fit16_counts_utf16_units():
    assert _fit16("abc", 2) == "ab" and _fit16("😀😀", 3) == "😀" and _fit16(None, 5) == "" and _fit16("سلام", 60) == "سلام"


def test_column_cache_is_per_database_object():
    """سجل التعديلات على قاعدة لسا ما ترقّت (جهاز أقدم) ما بيتأثر بقاعدة تانية مترقّية فتحناها قبلها."""
    new = Repo(Db.sqlite(), KEY); schema.create(new.db)
    assert new.log_change("a", "emp", 1, 1, "x", "1", "2")
    with old_shape():
        db = Db.sqlite(); schema.create(db)
    old = Repo(db, KEY)
    assert old.log_change("a", "emp", 1, 1, "x", "1", "2")
    assert int(db.one("SELECT COUNT(*) AS n FROM change_log")["n"]) == 1


# ------------------------------------------------------------------ لهجة SQL Server بلا سيرفر (هون): محاكي بيرفض صيغ SQLite
_SQLITE_ONLY = ("LIMIT ", "PRAGMA", "AUTOINCREMENT", "IFNULL(", "GROUP_CONCAT", "STRFTIME(", "JULIANDAY(", "||", "INSERT OR ",
                "ON CONFLICT", "DATETIME(", "SUBSTR(", " TRUE", " FALSE", "BOOLEAN")


class ServerDialect:
    """قاعدة SQLite بتتصرف كأنها SQL Server (kind=mssql): أي صيغة خاصة بـ SQLite بترمي، وTOP n / COL_LENGTH بتنترجم لتشتغل."""
    def __init__(self, db):
        self._db, self.kind, self.seen = db, "mssql", []

    def __getattr__(self, k):
        return getattr(self._db, k)

    def _sql(self, sql):
        import re
        up = " " + sql.upper()
        bad = [x for x in _SQLITE_ONLY if x in up]
        assert not bad, "صيغة SQLite على SQL Server: %s ← %s" % (bad, sql)
        self.seen.append(sql)
        m = re.match(r"(?is)^\s*SELECT\s+TOP\s+(\d+)\s+(.*)$", sql)
        if m:
            sql = "SELECT " + m.group(2) + " LIMIT " + m.group(1)
        m = re.search(r"COL_LENGTH\('(\w+)','(\w+)'\)", sql)
        if m:
            have = m.group(2) in {c["name"] for c in self._db.q("PRAGMA table_info(%s)" % m.group(1))}
            sql = "SELECT %s AS n" % ("2" if have else "NULL")
        return sql

    def q(self, sql, params=()):
        return self._db.q(self._sql(sql), params)

    def one(self, sql, params=()):
        return self._db.one(self._sql(sql), params)

    def x(self, sql, params=()):
        return self._db.x(self._sql(sql), params)

    def many(self, sql, rows):
        return self._db.many(self._sql(sql), rows)

    def insert(self, table, data):
        self._sql("INSERT INTO %s(%s)" % (table, ",".join(data)))
        return self._db.insert(table, data)


def test_change_log_sql_in_server_dialect():
    """سجل التعديلات والتوقيع والصفحات والتراجع وتعديل/حذف البصمة — بفروع SQL Server (TOP، COL_LENGTH، LIKE بأقواس)."""
    base = upgraded("sqlite").db
    db = ServerDialect(base)
    r = Repo(db, KEY); r.actor = "admin"
    e1 = r.db.one("SELECT id FROM employees WHERE code='101'")["id"]
    assert r.log_change("admin", "emp", e1, e1, "الهاتف", "1", "2", reason="طلب الموظف")
    r.log_changes([("emp", e1, e1, "فعّال", 1, 0), ("emp", e1, e1, "فعّال", 0, 1)], "admin")
    p = r.db.q("SELECT id FROM punches WHERE ts>=? ORDER BY id", ("2026-12-01",))[0]["id"]
    cid = r.edit_punch(p, "2026-12-01 07:59", None, "تصحيح", "admin")
    r.undo_change(cid, "admin")
    cid = r.delete_punch(p, "مكررة", "admin"); r.undo_change(cid, "admin")
    for f in (None, {"usr": "admin"}, {"emp_id": e1}, {"entity": ["punch"]}, {"d_from": "2026-01-01", "d_to": "2099-01-01"}, {"q": "تصحيح"}):
        pg = r.change_page(f, 0, 2)
        assert r.change_count(f) >= len(pg) and (not pg or r.change_page(f, pg[-1]["id"], 2) is not None)
    assert r.recent_changes(3) and "admin" in r.change_users()
    v = r.change_verify(5)                                         # نافذة صغيرة: السابق برّا النافذة بيندوّر عليه بالقاعدة
    assert v["ok"] and v["checked"] == 5
    v = r.change_verify(None)
    assert v["ok"] and v["legacy"] == len(EXP["changes"]) and v["checked"] == 7
    assert any(s.lstrip().upper().startswith("SELECT TOP") for s in db.seen)
