"""100.40.0: مهلة 4 ثواني لخيط الواجهة على SQL Server (100.39.1) كانت تقطع ترقية الجداول عند الفتح على سيرفر بطيء،
فالبرنامج ما بيفتح. العمليات الطويلة المقصودة (تجهيز القاعدة، النقل، العمليات الإدارية) بتاخد المهلة العادية."""
import threading

from zkdesk import netsys, schema, sqlsrv


def test_slow_lifts_gui_timeout_only_inside():
    assert sqlsrv._gui()
    with sqlsrv.slow():
        assert not sqlsrv._gui()
        with sqlsrv.slow():
            assert not sqlsrv._gui()
        assert not sqlsrv._gui()
    assert sqlsrv._gui()


def test_slow_is_per_thread():
    seen = []
    with sqlsrv.slow():
        t = threading.Thread(target=lambda: seen.append(getattr(sqlsrv._SLOW, "n", 0))); t.start(); t.join()
    assert seen == [0]


def test_schema_create_and_migrate_run_slow(monkeypatch):
    seen = []
    monkeypatch.setattr(schema, "_create_slow", lambda db, force=False: seen.append(("create", sqlsrv._gui())))
    schema.create(object())
    monkeypatch.setattr(netsys, "_migrate", lambda *a: seen.append(("migrate", sqlsrv._gui())))
    netsys.migrate(None, None)
    assert seen == [("create", False), ("migrate", False)]
    assert sqlsrv._gui()


def test_slow_resets_after_error():
    try:
        with sqlsrv.slow():
            raise ValueError
    except ValueError:
        pass
    assert sqlsrv._gui()
