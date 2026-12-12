"""100.17.8: تشغيل سريع على الشبكة — تجهيز القاعدة مرة واحدة، وكل تشغيل بعدها استعلام واحد."""
from zkdesk import schema
from zkdesk.sqlsrv import Db


class CountDb:
    def __init__(self, db, kind="mssql"):
        self.db, self.kind, self.n = db, kind, 0

    def __getattr__(self, k):
        f = getattr(self.db, k)
        if k in ("q", "one", "x", "insert"):
            def w(*a, **kw):
                self.n += 1; return f(*a, **kw)
            return w
        return f


def _db():
    return Db.sqlite()


def test_second_start_is_one_query():
    d = _db(); schema.create(d)
    assert schema.up_to_date(d)
    c = CountDb(d)                       # كأنها SQL Server على الشبكة
    assert schema.create(c) is False and c.n == 1


def test_changed_shape_runs_full(monkeypatch):
    d = _db(); schema.create(d)
    monkeypatch.setattr(schema, "stamp", lambda: "different")
    c = CountDb(d, "sqlite")
    assert schema.up_to_date(d) is False


def test_force_repair_runs_full(monkeypatch):
    d = _db(); schema.create(d)
    ran = []
    monkeypatch.setattr(schema, "_create", lambda db: ran.append(1))
    c = CountDb(d)
    assert schema.create(c) is False and not ran          # تشغيل عادي: تخطٍّ سريع
    assert schema.create(c, force=True) is True and ran   # «إصلاح القاعدة»: فحص كامل
