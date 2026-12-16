"""اختبارات المرحلة 1: التشفير + المستودع. تعمل على SQLite محلياً وعلى SQL Server إن وُجدت متغيرات ZK_TEST_MSSQL."""
import os, sys
import pytest
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from zkdesk import crypto, schema
from zkdesk.sqlsrv import Db
from zkdesk.repo import Repo

KEY = bytes(range(32))


def make_dbs():
    dbs = [("sqlite", Db.sqlite())]
    cs = os.environ.get("ZK_TEST_MSSQL")
    if cs:
        d = Db.mssql(cs)
        for t in ("leaves", "loans", "adjustments", "audit", "punches", "devices", "holidays", "employees", "patterns", "shifts", "departments", "users", "meta"):
            d.x("IF OBJECT_ID('%s') IS NOT NULL DROP TABLE %s" % (t, t))
        dbs.append(("mssql", d))
    return dbs


@pytest.fixture(params=[n for n, _ in make_dbs()])
def repo(request):
    # SQL Server LocalDB على أجهزة البناء أحياناً بيعلّق أول طلب بعد إسقاط الجداول (Query timeout) — محاولة تانية
    # باتصال جديد بدل ما يفشل البناء كله على خلل بالجهاز مش بالكود.
    for attempt in (1, 2):
        d = dict(make_dbs())[request.param]
        try:
            schema.create(d)
            return Repo(d, KEY)
        except ConnectionError:
            if attempt == 2 or request.param != "mssql":
                raise


def test_crypto_roundtrip_and_aad():
    f = crypto.Fields(KEY)
    t = f.enc("phone", "0599123456")
    assert t.startswith("enc1:") and "0599" not in t
    assert f.dec("phone", t) == "0599123456"
    with pytest.raises(crypto.BadKey):
        f.dec("email", t)                       # قيمة منقولة لحقل آخر
    with pytest.raises(crypto.BadKey):
        crypto.Fields(bytes(32)).dec("phone", t)  # مفتاح خاطئ


def test_employee_crud_and_encryption(repo):
    did = repo.add_department("المحاسبة")
    sid = repo.add_shift("صباحية")
    eid = repo.add_employee(code="7", name_ar="أحمد", dept_id=did, shift_id=sid, phone="0599", national_id="400123456", base_salary=3500.5, hourly_rate=25)
    raw = repo.db.one("SELECT phone,national_id,base_salary FROM employees WHERE id=?", (eid,))
    assert all(v.startswith("enc1:") for v in raw.values())        # لا شيء حساس نصاً صريحاً في القاعدة
    e = repo.employee(eid)
    assert e["phone"] == "0599" and e["base_salary"] == 3500.5 and e["name"] == "أحمد"
    repo.update_employee(eid, base_salary=4000, job_title="محاسب")
    e = repo.employee(eid)
    assert e["base_salary"] == 4000 and e["job_title"] == "محاسب" and e["phone"] == "0599"
    assert len(repo.employees()) == 1
    repo.delete_employee(eid)
    assert repo.employees() == []


def test_employee_bank_and_photo(repo):
    """بيانات البنك مشفّرة كالهاتف/الهوية، والصور (شخصية/هوية) تُحفظ Base64 بلا تشفير (نفس معاملة
    الصور ببقية البرنامج) — طلب المستخدم: بيانات البنك وعنوان البنك + صورة شخصية وصورة الهوية."""
    eid = repo.add_employee(code="55", name_ar="سارة", bank_name="بنك فلسطين", bank_account="123456789",
                             bank_iban="PS00PALS000000000001234567890", bank_address="فرع غزة",
                             photo_b64="cGhvdG8=", id_photo_b64="aWQ=")
    raw = repo.db.one("SELECT bank_account,bank_iban,bank_name,photo_b64 FROM employees WHERE id=?", (eid,))
    assert raw["bank_account"].startswith("enc1:") and raw["bank_iban"].startswith("enc1:")
    assert raw["bank_name"] == "بنك فلسطين"           # اسم البنك وعنوانه ليسا من الحقول الحسّاسة المشفّرة
    assert raw["photo_b64"] == "cGhvdG8="              # الصورة تُخزَّن كما هي (Base64) بلا تشفير
    e = repo.employee(eid)
    assert e["bank_account"] == "123456789" and e["bank_iban"] == "PS00PALS000000000001234567890"
    assert e["bank_address"] == "فرع غزة" and e["photo_b64"] == "cGhvdG8=" and e["id_photo_b64"] == "aWQ="
    repo.update_employee(eid, photo_b64="")
    assert repo.employee(eid)["photo_b64"] == ""


def test_validation(repo):
    repo.add_employee(code="1", name_ar="أ")
    with pytest.raises(ValueError):
        repo.add_employee(code="1", name_ar="ب")
    with pytest.raises(ValueError):
        repo.add_employee(code=" ")
    with pytest.raises(ValueError):
        repo.add_department("  ")


def test_department_delete_keeps_employee(repo):
    did = repo.add_department("المبيعات")
    eid = repo.add_employee(code="9", name_ar="ليلى", dept_id=did)
    repo.delete_department(did)
    assert repo.employee(eid)["dept_id"] is None


def test_tx_rollback(repo):
    try:
        with repo.db.tx():
            repo.db.raw.cursor().execute("INSERT INTO departments(name_ar) VALUES('تجربة')")
            raise RuntimeError("x")
    except RuntimeError:
        pass
    assert not any(d["name_ar"] == "تجربة" for d in repo.departments())
