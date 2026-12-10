import os
import pytest
from zkdesk import crypto, dbpass, dbsettings, sqlsrv, schema, vault, perms


@pytest.fixture
def env(tmp_path, monkeypatch):
    monkeypatch.setenv("ZK_DESK_DIR", str(tmp_path))
    return tmp_path


def test_verify_and_change_password(env):
    kf = str(env / "dbkey.json"); dbpass.create(kf, "secret1")
    assert dbsettings.verify(kf, "secret1") and not dbsettings.verify(kf, "nope")
    dbsettings.change_password(kf, "secret1", "secret2")
    assert dbsettings.verify(kf, "secret2") and not dbsettings.verify(kf, "secret1")
    with pytest.raises(ValueError):
        dbsettings.change_password(kf, "secret2", "123")
    with pytest.raises(crypto.BadKey):
        dbsettings.change_password(kf, "wrong", "secret3")


def test_ask_always_flag_and_silent_unlock(env, monkeypatch):
    kf = str(env / "dbkey.json"); dbpass.create(kf, "secret1")
    store = {}
    monkeypatch.setattr(vault, "remember", lambda n, t: store.__setitem__(n, t) or True)
    monkeypatch.setattr(vault, "recall", lambda n: store.get(n))
    monkeypatch.setattr(vault, "forget", lambda n: store.pop(n, None))
    assert dbsettings.silent_unlock(kf) is None             # لا كلمة محفوظة
    store["dbpass"] = "secret1"
    assert dbsettings.silent_unlock(kf) is not None          # فتح تلقائي
    dbsettings.set_ask_always(True)
    assert dbsettings.ask_always() and "dbpass" not in store and dbsettings.silent_unlock(kf) is None
    assert dbsettings.set_ask_always(False, "secret1") and not dbsettings.ask_always()
    assert dbsettings.silent_unlock(kf) is not None
    dbsettings.change_password(kf, "secret1", "secret9")      # الكلمة المحفوظة تُحدَّث
    assert store["dbpass"] == "secret9" and dbsettings.silent_unlock(kf) is not None
    store["dbpass"] = "stale"
    assert dbsettings.silent_unlock(kf) is None              # كلمة قديمة → تظهر النافذة


def test_info_sqlite(env):
    cf = str(env / "conn.json"); sqlsrv.provision_local(cf)
    db = sqlsrv.open_db(cf, b"k" * 32); schema.create(db)

    class R:
        pass
    r = R(); r.db = db
    i = dbsettings.info(r, cf)
    assert i["kind"].startswith("SQLite") and i["size_mb"] > 0 and i["employees"] == 0


def test_dbsettings_permission_admin_only():
    assert "dbsettings" in perms.ALL
    assert perms.can(perms.parse({"role": "admin"}), "dbsettings")
    for role in ("hr", "accountant", "supervisor", "viewer"):
        assert not perms.can(set(perms.role_perms(role).split(",")), "dbsettings")


def test_extended_perms_backward_compat_and_negatives():
    from zkdesk import perms
    old = perms.parse({"role": "custom", "perms": "employees,employees.edit"})
    assert perms.can(old, "employees.add") and perms.can(old, "employees.delete") and perms.can(old, "employees.sensitive")
    pstr, xstr = perms.encode({"employees", "employees.edit", "employees.add"})
    g = perms.parse({"role": "custom", "perms": pstr, "perms_x": xstr})
    assert perms.can(g, "employees.add")
    assert not perms.can(g, "employees.delete") and not perms.can(g, "employees.sensitive")
    assert perms.parse({"role": "admin", "perms": ""}) == {"*"}


def test_scope_hours_lock_limit():
    from datetime import datetime
    from zkdesk import perms
    assert perms.scope({"dept_scope": ""}) is None and perms.scope({"dept_scope": "2,5"}) == {2, 5}
    assert perms.hours_ok("", None) and perms.hours_ok("08:00-18:00", datetime(2026, 1, 1, 9, 0)) and not perms.hours_ok("08:00-18:00", datetime(2026, 1, 1, 20, 0))
    assert perms.hours_ok("22:00-06:00", datetime(2026, 1, 1, 23, 30)) and perms.hours_ok("22:00-06:00", datetime(2026, 1, 1, 3, 0))
    assert perms.lock_minutes("2026-01-01 10:10", datetime(2026, 1, 1, 10, 0)) == 11 and perms.lock_minutes("", None) == 0
    assert perms.over_limit({"max_amount": 500}, 600) and not perms.over_limit({"max_amount": 500}, 500) and not perms.over_limit({"max_amount": 0}, 10 ** 6)


def test_users_extra_and_dept_scope():
    from zkdesk import schema
    from zkdesk.sqlsrv import Db
    from zkdesk.repo import Repo
    db = Db.sqlite(); schema.create(db); r = Repo(db, bytes(range(32)))
    r.add_user("boss", "Boss", "Abcdef-123456-Xy", "admin", "*")
    uid = r.add_user("sup1", "Sup", "Abcdef-123456-Xy", "custom", "employees", {"perms_x": "-employees.delete", "dept_scope": "3", "max_amount": 250, "login_hours": "08:00-17:00"})
    u = [x for x in r.users() if x["id"] == uid][0]
    assert u["dept_scope"] == "3" and float(u["max_amount"]) == 250 and u["login_hours"] == "08:00-17:00" and u["perms_x"] == "-employees.delete"
    r.update_user(uid, "Sup", "custom", "employees", True, {"dept_scope": ""})
    assert [x for x in r.users() if x["id"] == uid][0]["dept_scope"] == ""
