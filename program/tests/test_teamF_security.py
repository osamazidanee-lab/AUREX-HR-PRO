"""Team F: security / backup / update regressions."""
import os, sys

sys.path.insert(0, os.path.dirname(__file__))
from test_mobile import mk
from zkdesk import backup

PW = "password12"


def _seed():
    r = mk()
    d = r.add_department("d1")
    e = r.add_employee(code="1", name_ar="a", hourly_rate=1, salary_type="hourly", dept_id=d)
    r.db.x("INSERT INTO leaves(emp_id,kind,start_d,end_d) VALUES(?,?,?,?)", (e, "annual", "2026-01-01", "2026-01-02"))
    return r, e


def _dirty(r):
    """A failed write (duplicate key) leaves SQLite's shared connection inside an open transaction."""
    try:
        r.db.x("INSERT INTO meta(k,v) VALUES('dup','1')")
        r.db.x("INSERT INTO meta(k,v) VALUES('dup','1')")
    except Exception:
        pass
    assert r.db.raw.in_transaction


def test_section_restore_employees_keeps_leaves_after_failed_write():
    r, e = _seed()
    blob = backup.make(r, PW)
    _dirty(r)
    backup.restore(r, blob, PW, ["employees"])
    assert r.db.one("SELECT COUNT(*) AS c FROM leaves")["c"] == 1          # ON DELETE CASCADE must not fire
    assert r.db.one("SELECT COUNT(*) AS c FROM employees")["c"] == 1


def test_section_restore_departments_keeps_employee_department():
    r, e = _seed()
    blob = backup.make(r, PW)
    _dirty(r)
    backup.restore(r, blob, PW, ["departments"])
    assert r.db.one("SELECT dept_id FROM employees WHERE id=?", (e,))["dept_id"] is not None   # ON DELETE SET NULL must not fire


def test_restore_turns_foreign_keys_back_on():
    r, e = _seed()
    blob = backup.make(r, PW)
    _dirty(r)
    backup.restore(r, blob, PW, ["employees"])
    assert r.db.one("PRAGMA foreign_keys")["foreign_keys"] == 1
