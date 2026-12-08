"""ZK Doctor: الفحوصات والإصلاحات (لا حذف، لا أسرار في التقرير)."""
import os, sys, json, zipfile
from datetime import datetime, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from zkdoctor import checks as C


@pytest.fixture
def x(tmp_path):
    c = C.Ctx(str(tmp_path / "app"), str(tmp_path / "bk")); c.windows = False
    c.drivers = lambda: ["ODBC Driver 18 for SQL Server"]; c.tcp = lambda h, p, t=4: None; c.free_mb = lambda p: 5000
    c.machine_id = lambda: "AAAA-BBBB-CCCC"; return c


def st(res, cid):
    return next(c for c in res if c.id == cid)


def test_clean_machine_is_not_failing(x):
    os.makedirs(x.app_dir); res = C.run_all(x)
    assert not [c for c in res if c.status == C.FAIL and c.id in ("folder", "disk", "config", "odbc", "backups", "clock")]


def test_missing_folder_fix(x):
    c = st(C.run_all(x), "folder"); assert c.status == C.WARN and c.fix == "mkdir"
    assert C.apply_fix("mkdir", x)[0] and os.path.isdir(x.app_dir)


def test_config_corrupt_quarantined_not_deleted(x):
    os.makedirs(x.app_dir); open(os.path.join(x.app_dir, "conn.json"), "w").write("{bad json"); open(os.path.join(x.app_dir, "dbkey.json"), "w").write('{"a":1,"b":2}')
    c = st(C.run_all(x), "config"); assert c.status == C.FAIL and c.fix == "reset_config"
    ok, msg = C.apply_fix(c.fix, x); assert ok
    assert not os.path.exists(os.path.join(x.app_dir, "conn.json"))
    q = os.path.join(x.app_dir, "quarantine"); sub = os.listdir(q)[0]
    assert sorted(os.listdir(os.path.join(q, sub))) == ["conn.json", "dbkey.json"]          # لم يُحذف شيء


def test_config_valid(x):
    os.makedirs(x.app_dir)
    json.dump({"server": ".\\SQLEXPRESS", "database": "d", "cred": "x"}, open(os.path.join(x.app_dir, "conn.json"), "w")); json.dump({"a": 1, "b": 2}, open(os.path.join(x.app_dir, "dbkey.json"), "w"))
    assert st(C.run_all(x), "config").status == C.OK


def test_no_odbc(x):
    x.drivers = lambda: ["SQLite3 ODBC Driver"]; c = st(C.run_all(x), "odbc"); assert c.status == C.FAIL and "ODBC Driver 18" in c.manual


def test_stopped_service_fix(x):
    x.windows = True; x.services = lambda: [("MSSQL$SQLEXPRESS", "STOPPED")]; started = []
    x.start_service = lambda n: (started.append(n) or (True, ""))
    c = st(C.run_all(x), "service"); assert c.status == C.FAIL and c.fix == "start_sql:MSSQL$SQLEXPRESS"
    assert C.apply_fix(c.fix, x)[0] and started == ["MSSQL$SQLEXPRESS"]


def test_backups_bad_and_old(x):
    os.makedirs(x.backups)
    good = os.path.join(x.backups, "a.zkbak"); open(good, "wb").write(C.MAGIC + b"x" * 80)
    bad = os.path.join(x.backups, "b.zkbak"); open(bad, "wb").write(b"junk")
    c = st(C.run_all(x), "backups"); assert c.status == C.FAIL and "b.zkbak" in c.detail
    assert C.apply_fix(c.fix, x)[0] and os.path.exists(good) and os.path.exists(os.path.join(x.backups, "quarantine", "b.zkbak")) and not os.path.exists(bad)
    assert st(C.run_all(x), "backups").status == C.OK
    x.now = lambda: datetime.now() + timedelta(days=20); assert st(C.run_all(x), "backups").status == C.WARN


def test_clock_and_net_and_disk(x):
    os.makedirs(x.app_dir); x.now = lambda: datetime(2019, 1, 1); assert st(C.run_all(x), "clock").status == C.FAIL
    x.free_mb = lambda p: 50; assert st(C.run_all(x), "disk").status == C.FAIL
    def no(h, p, t=4): raise OSError("down")
    x.tcp = no; assert st(C.run_all(x), "net").status == C.WARN


def test_license_wrong_machine_archive(x, monkeypatch):
    os.makedirs(x.app_dir); open(os.path.join(x.app_dir, "license.dat"), "w").write("ZKLIC5-XXXX")
    from zkapp import license as lic
    monkeypatch.setattr(lic, "parse", lambda t, m=None: (False, "هذا الكود صُدر لجهاز آخر", None))
    c = st(C.run_all(x), "license"); assert c.status == C.FAIL and c.fix == "archive_license" and "AAAA-BBBB-CCCC" in c.manual
    assert C.apply_fix(c.fix, x)[0] and not os.path.exists(os.path.join(x.app_dir, "license.dat"))


def test_report_has_no_secrets_and_score(x):
    os.makedirs(x.app_dir); open(os.path.join(x.app_dir, "dbkey.json"), "w").write('{"secret_marker":"TOPSECRET","b":1}')
    res = C.run_all(x); p = C.export_report(res, str(x.app_dir) + "_out", x)
    z = zipfile.ZipFile(p); allt = "".join(z.read(n).decode("utf-8") for n in z.namelist())
    assert "TOPSECRET" not in allt and "dbkey.json" in allt and 0 <= C.score(res) <= 100
